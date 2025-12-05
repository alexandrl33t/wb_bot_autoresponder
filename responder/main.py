import os
import time
import random
import threading
from concurrent.futures import ThreadPoolExecutor, Future
from typing import Dict, Optional, List

import schedule
import telebot
from dotenv import load_dotenv

from Autoresponder import Autoresponder

import logging

# === БД и модели ===
from utils.database import get_db_session
from database.models import (
    Cabinet,
    Subscription,
    SubscriptionStatus,
)
from responder.config import setup_logging

setup_logging()
logger = logging.getLogger(__name__)
load_dotenv()

TELEBOT_TOKEN = os.getenv("TELEBOT_TOKEN")
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "6"))
CLIENT_RETRIES = int(os.getenv("CLIENT_RETRIES", "3"))
RETRY_SLEEP_SEC = int(os.getenv("RETRY_SLEEP_SEC", "300"))
SCHEDULE_SECONDS = int(os.getenv("SCHEDULE_SECONDS", "30"))

bot = telebot.TeleBot(TELEBOT_TOKEN)

# Постоянный пул воркеров
_executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="client")

_running: Dict[str, Future] = {}
_running_lock = threading.Lock()
_tick_lock = threading.Lock()


# ---------------- Вспомогательные ----------------
class Update:
    def __init__(
        self,
        key_table: str,
        name: str,
        wb_token: str,
        bot: telebot.TeleBot = None,
        only_for_comments: bool = False,
    ):
        self.client = Autoresponder(key_table, name, wb_token, bot, only_for_comments)

    def start(self):
        self.client.start_autoresponder()


def _client_key(name: str, key_table: str) -> str:
    return f"{name}::{key_table or 'no_key'}"


def _on_done(client_key: str):
    """Удалить клиента из пула при завершении."""
    with _running_lock:
        _running.pop(client_key, None)
    logger.info("[DONE] %s", client_key)


def _run_client_task(key_table: str, name: str, wb_token: str, only_for_comments: bool):
    """Запуск клиента с ретраями."""
    time.sleep(random.uniform(0, 1.5))
    for attempt in range(1, CLIENT_RETRIES + 1):
        try:
            updater = Update(key_table, name, wb_token, bot, only_for_comments)
            updater.start()
            return
        except Exception as ex:
            msg = f"ERROR AUTORESPONDER name:{name} try:{attempt}/{CLIENT_RETRIES} Error: {ex}"
            logger.exception(msg)
            if attempt < CLIENT_RETRIES:
                time.sleep(RETRY_SLEEP_SEC)


# ---------------- Логика подписок ----------------
def _pick_subscription_for_cabinet(db, cab: Cabinet) -> Optional[Subscription]:
    """
    Новая логика:
      1) Если у кабинета задан sub_id — пробуем по нему.
      2) Иначе ищем активную подписку пользователя.
      3) Если нашли — привязываем к кабинету.
    """
    # 1. Прямая связь через sub_id
    if cab.sub_id:
        sub = (
            db.query(Subscription)
            .filter(
                Subscription.id == cab.sub_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
            .first()
        )
        if sub:
            return sub

    # 2. Ищем активную подписку пользователя
    sub = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == cab.user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
        )
        .order_by(Subscription.created_at.desc())
        .first()
    )

    # 3. Привязываем к кабинету, если нашли
    if sub:
        try:
            cab.sub_id = sub.id
            db.add(cab)
            db.commit()
            logger.debug("[DB] Attached sub_id=%s to cabinet %s", sub.id, cab.id)
        except Exception:
            db.rollback()
            logger.warning("[DB] Failed to attach sub_id to cabinet %s", cab.id)

    return sub


def _remaining_free(sub: Subscription) -> int:
    return max(0, (sub.free_responses_limit or 0) - (sub.used_responses or 0))


# ---------------- Получение клиентов ----------------
def get_clients() -> List[dict]:
    """
    Возвращает список активных кабинетов с рабочими токенами и таблицами.
    """
    db = get_db_session()
    clients: List[dict] = []
    skipped = 0

    try:
        cabinets: List[Cabinet] = (
            db.query(Cabinet).filter(Cabinet.is_active.is_(True)).all()
        )
        if not cabinets:
            return clients

        for cab in cabinets:
            sub = _pick_subscription_for_cabinet(db, cab)
            if not sub:
                logger.info(
                    f"Skip cabinet {cab.id}: no active subscription for user {cab.user_id}"
                )
                skipped += 1
                continue

            if not sub.is_active_effective:
                logger.info(
                    f"Skip cabinet {cab.id}: limit exhausted (remaining={_remaining_free(sub)})"
                )
                skipped += 1
                continue

            clients.append(
                {
                    "enabled": True,
                    "name": cab.legal_entity_name or f"cabinet-{cab.id}",
                    "wb_token": cab.wb_token,
                    "key_table": cab.spreadsheet_key or "",
                    "only_for_comments": cab.only_for_comments,
                }
            )

        if skipped:
            logger.info(
                f"Filtered out {skipped} cabinet(s) with expired or missing subscriptions"
            )

        return clients

    except Exception as e:
        logger.exception(f"Failed to fetch clients from DB {e}")
        return clients
    finally:
        try:
            db.close()
        except Exception:
            pass


# ---------------- Планировщик ----------------
def all_start_to_user():
    """Каждый тик: обновить список клиентов и запустить новые."""
    with _tick_lock:
        clients = None
        for i in range(3):
            try:
                clients = get_clients()
                logger.info("Got clients: %d", len(clients))
                break
            except Exception as ex:
                warn = f"[WARN] Clients not loaded (try {i + 1}): {ex}"
                logger.warning(warn)
                try:
                    bot.send_message("-1002417112074", warn)
                except Exception:
                    pass
                time.sleep(60)

        if not clients:
            return

        enabled = [c for c in clients if c.get("enabled")]
        if not enabled:
            logger.info("No enabled clients (DB)")
            return

        added = 0
        with _running_lock:
            dead = [k for k, f in _running.items() if f.done()]
            for k in dead:
                _running.pop(k, None)

            for c in enabled:
                key = _client_key(c["name"], c.get("key_table"))
                if key in _running:
                    continue  # уже бежит

                fut = _executor.submit(
                    _run_client_task,
                    c.get("key_table") or "",
                    c["name"],
                    c["wb_token"],
                    c["only_for_comments"],
                )
                fut.add_done_callback(lambda f, k=key: _on_done(k))
                _running[key] = fut
                added += 1

        logger.info(
            "[TICK] enabled=%d, running=%d, added_now=%d",
            len(enabled),
            len(_running),
            added,
        )


def main():
    """Главная точка входа."""
    all_start_to_user()
    schedule.every(SCHEDULE_SECONDS).seconds.do(all_start_to_user)
    logger.info(
        "[INFO] scheduler started: every %d sec, MAX_WORKERS=%d",
        SCHEDULE_SECONDS,
        MAX_WORKERS,
    )

    try:
        while True:
            schedule.run_pending()
            time.sleep(0.2)
    finally:
        _executor.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
