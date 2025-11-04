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
MAX_WORKERS = int(
    os.getenv("MAX_WORKERS", "6")
)  # верхняя граница параллельных клиентов
CLIENT_RETRIES = int(os.getenv("CLIENT_RETRIES", "3"))  # ретраи на клиента
RETRY_SLEEP_SEC = int(os.getenv("RETRY_SLEEP_SEC", "300"))
SCHEDULE_SECONDS = int(os.getenv("SCHEDULE_SECONDS", "30"))  # тик планировщика

bot = telebot.TeleBot(TELEBOT_TOKEN)

# Постоянный пул воркеров (живёт всё время программы)
_executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="client")

# Таблица «кто сейчас выполняется»: key -> Future
_running: Dict[str, Future] = {}
_running_lock = threading.Lock()

# Чтобы не накладывались одновременные тики добавления задач
_tick_lock = threading.Lock()

# ---------------- Вспомогательное ----------------


class Update:
    def __init__(
        self, key_table: str, name: str, wb_token: str, bot: telebot.TeleBot = None
    ):
        self.client = Autoresponder(key_table, name, wb_token, bot)

    def start(self):
        self.client.start_autoresponder()


def _client_key(name: str, key_table: str) -> str:
    """Уникальный ключ клиента, чтобы не запускать дубли."""
    return f"{name}::{key_table or 'no_key'}"


def _on_done(client_key: str):
    """Коллбек: удалить клиента из _running по завершении задачи."""
    with _running_lock:
        _running.pop(client_key, None)
    print(f"[INFO] done: {client_key}")


def _run_client_task(key_table: str, name: str, wb_token: str):
    """Задача для пула: ретраи + запуск клиента."""
    time.sleep(random.uniform(0, 1.5))
    for attempt in range(1, CLIENT_RETRIES + 1):
        try:
            updater = Update(key_table, name, wb_token, bot)
            updater.start()
            return
        except Exception as ex:
            msg = f"ERROR AUTORESPONDER name:{name} try:{attempt}/{CLIENT_RETRIES} Error: {ex}"
            logger.exception(msg)
            # try:
            #     bot.send_message("-1002417112074", msg)
            # except Exception:
            #     logger.warning("Failed to send error message to Telegram", exc_info=True)
            if attempt < CLIENT_RETRIES:
                time.sleep(RETRY_SLEEP_SEC)


# ---------------- Логика отбора клиентов из БД ----------------


def _pick_subscription_for_cabinet(db, user_id, cabinet_id) -> Optional[Subscription]:
    """Сначала активная, привязанная к кабинету; если нет — любая активная у пользователя."""
    sub = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
            Subscription.cabinet_id == cabinet_id,
        )
        .first()
    )
    if sub:
        return sub
    return (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
        )
        .order_by(Subscription.created_at.asc())
        .first()
    )


def _remaining_free(sub: Subscription) -> int:
    return max(0, (sub.free_responses_limit or 0) - (sub.used_responses or 0))


def get_clients() -> List[dict]:
    """
    Из БД получаем список запусков autoresponder'а.
    Возвращаем список словарей с полями:
      - enabled: bool
      - name: str
      - wb_token: str
      - key_table: str | ""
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
            sub = _pick_subscription_for_cabinet(db, cab.user_id, cab.id)
            if not sub:
                logger.info(
                    f"Skip cabinet {cab.id}: no active subscription for user {cab.user_id}"
                )
                skipped += 1
                continue

            if not sub.is_active_effective:
                logger.info(
                    f"Skip cabinet {cab.id}: FREE limit exhausted (remaining={_remaining_free(sub)})"
                )
                skipped += 1
                continue

            clients.append(
                {
                    "enabled": True,
                    "name": cab.legal_entity_name or f"cabinet-{cab.id}",
                    "wb_token": cab.wb_token,  # EncryptedString расшифруется ORM'ом
                    "key_table": cab.spreadsheet_key or "",
                }
            )

        if skipped:
            logger.info(
                f"Filtered out {skipped} cabinet(s) due to subscription constraints"
            )

        return clients

    except Exception:
        logger.exception("Failed to fetch clients from DB")
        return clients
    finally:
        try:
            db.close()
        except Exception:
            pass


# ---------------- Планировщик ----------------


def all_start_to_user():
    """Каждый тик: читаем список клиентов из БД и ДОБАВЛЯЕМ в пул только тех, кто ещё не бежит."""
    with _tick_lock:
        clients = None
        for i in range(3):
            try:
                clients = get_clients()
                logger.info(f"Got clients: {len(clients)}")
                break
            except Exception as ex:
                warn = f"[WARN] Clients haven't got from DB\nError: {ex}"
                print(warn)
                try:
                    bot.send_message("-1002417112074", warn)
                except Exception:
                    pass
                time.sleep(60)
        if clients is None:
            return

        enabled = [c for c in clients if c.get("enabled")]
        if not enabled:
            print("[INFO] No enabled clients (DB)")
            return

        added = 0
        with _running_lock:
            # почистим «зомби»
            dead = [k for k, f in _running.items() if f.done()]
            for k in dead:
                _running.pop(k, None)

            for c in enabled:
                key = _client_key(c["name"], c.get("key_table"))
                if key in _running:
                    continue  # уже бежит

                fut = _executor.submit(
                    _run_client_task, c.get("key_table") or "", c["name"], c["wb_token"]
                )
                fut.add_done_callback(lambda f, k=key: _on_done(k))
                _running[key] = fut
                added += 1

        print(
            f"[INFO] tick: enabled={len(enabled)}, running={len(_running)}, added_now={added}]"
        )


def main():
    # Первый прогон сразу
    all_start_to_user()

    # Планировщик: каждые SCHEDULE_SECONDS
    schedule.every(SCHEDULE_SECONDS).seconds.do(all_start_to_user)
    print(
        f"[INFO] scheduler started: every {SCHEDULE_SECONDS} second(s), MAX_WORKERS={MAX_WORKERS}"
    )

    try:
        while True:
            schedule.run_pending()
            time.sleep(0.2)
    finally:
        _executor.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
