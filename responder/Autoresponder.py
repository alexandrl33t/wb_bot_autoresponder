import datetime
import json
import logging
import os
import time
from typing import Dict, List, Optional

import gspread
from dotenv import load_dotenv
from gspread.utils import ValueInputOption

import all_requests
from utils.database import (
    increment_used_response_by_spreadsheet,
    add_feedback_response_by_spreadsheet,
)

load_dotenv()

GOOGLE_TABLE_KEY_DATA_OF_PATTERNS = os.getenv("GOOGLE_TABLE_KEY_DATA_OF_PATTERNS")
ERROR_SLEEP_TIME = 60
MAX_RETRIES = 3
logger = logging.getLogger(__name__)


class Autoresponder:
    send_message: Optional[tuple] = None

    def __init__(self, key_table, name, wb_token, bot=None, only_for_comments=False):
        self.key_table = key_table
        self.name = name
        self.wb_token = wb_token
        self.gc = gspread.service_account(filename="credentials.json")
        self.sh = self.gc.open_by_key(key_table)
        self.characteristics = {}
        self.bot = bot
        self.only_for_comments = only_for_comments

    # ------------------ API DATA FETCHERS ------------------

    def _get_feedbacks(self) -> List[dict]:
        take = 5000
        rows = []
        res = all_requests.get_feedbacks(
            self.wb_token, "false", take, 0, name=self.name
        )
        if res is None or not res.ok:
            logger.warning("[%s] get_feedbacks failed", self.name)
            return []

        data = res.json().get("data", {})
        cnt_false = data.get("countUnanswered", 0)
        logger.info("[%s] unanswered feedbacks: %s", self.name, cnt_false)

        for fb in data.get("feedbacks", []):
            total_text = ""
            has_comment = (
                bool(fb.get("pros")) or bool(fb.get("cons")) or bool(fb.get("text"))
            )
            if self.only_for_comments and not has_comment:
                continue
            if pros := fb.get("pros"):
                total_text += f"Преимущества: {pros}\n"
            if cons := fb.get("cons"):
                total_text += f"Недостатки: {cons}\n"
            if text := fb.get("text"):
                total_text += f"Комментарий: {text}\n"
            if bables := fb.get("bables"):
                total_text += f"Теги: {bables}\n"
            if fb.get("photoLinks") or fb.get("video"):
                total_text += "Приложены фото или видео\n"
            total_text = total_text.strip()

            if not total_text:
                continue

            rows.append(
                {
                    "id": fb["id"],
                    "text": total_text,
                    "date_fb": fb["createdDate"],
                    "mark": fb["productValuation"],
                    "user_name": fb.get("userName", ""),
                    "subject_name": fb.get("subjectName", ""),
                    "nm_id": fb["productDetails"]["nmId"],
                    "supplier_article": fb["productDetails"]["supplierArticle"],
                }
            )

        return rows

    def _get_characteristics(self):
        characteristics: Dict[str, Dict[str, str]] = {}
        limit = 100
        nm_id = None
        updated_at = None
        cutoff = (datetime.datetime.now() - datetime.timedelta(days=90)).strftime(
            "%Y-%m-%d"
        )

        while True:
            resp = all_requests.get_cards(
                self.wb_token, limit, nm_id, updated_at, name=self.name
            )
            if resp is None or not resp.ok:
                print(f"[WARN][{self.name}] get_cards failed")
                break
            result = resp.json()
            total_cnt = result.get("cursor", {}).get("total", 0)
            if total_cnt == 0:
                break
            for card in result.get("cards", []):
                if card.get("updatedAt", "")[:10] <= cutoff:
                    continue
                nm_id = card.get("nmID")
                if not nm_id:
                    continue
                characteristics.setdefault(
                    nm_id,
                    {
                        "subject_name": card.get("subjectName", ""),
                        "title": card.get("title", ""),
                    },
                )
                for ch in card.get("characteristics", []):
                    name, value = ch.get("name"), ch.get("value")
                    if name:
                        characteristics[nm_id][name] = value
            if total_cnt < limit:
                break
            nm_id = result["cursor"].get("nmID")
            updated_at = result["cursor"].get("updatedAt")
        return characteristics

    def _compose_reply(self, obj) -> str:
        """Генерация ответа. Возвращён оригинальный PROMPT с бренд-тоном."""
        if hasattr(obj, "mark") or "mark" in obj:
            prompt = f"""
            Ты — живой, человечный и немного ироничный представитель бренда, который продаёт товары на маркетплейсе. 
            Ты отвечаешь на отзывы покупателей.
            
            ВХОД:
            - text={obj["text"]} — текст отзыва (НЕ цитируй и НЕ пересказывай его в ответе).  
            - mark={obj["mark"]} — оценка 1–5.  
            - user_name={obj["user_name"]} — имя клиента (может быть пустым/странным).  
            - subject_name={obj["subject_name"]} — название основного товара.  
            - nm_id={obj["nm_id"]} — артикул основного товара.  
            - characteristics={json.dumps(self.characteristics, ensure_ascii=False)} — словарь других наших товаров вида:
            {{Артикул: {{Название характеристики: значение характеристики, ...}} }}   
            
            ЦЕЛЬ:
            - Дать искренний, дружеский, НЕ шаблонный ответ от лица представителя бренда.  
            - В тональности:  
              • 4–5★ — радость, лёгкий юмор, благодарность.  
              • 3★ — спокойный, нейтральный, с уважением к мнению.  
              • 1–2★ — тактичное участие и деликатная альтернатива, без оправданий и «товар не оправдал ожиданий».  
            
            ЖЁСТКИЕ ЗАПРЕТЫ:
            - Нельзя вставлять текст отзыва или метаданные (Оценка, Товар, Теги и пр.).  
            - Никаких фраз, которые подрывают бренд.  
            - Не упоминать возвраты, доставку, логику WB. Только про товар и эмоции.  
            
            СТИЛЬ:
            - Общение только на «вы».  
            - Приветствие с именем, если оно адекватное. Если имя пустое или странное — пишем без него («Здравствуйте!»).  
            - Тёплый, человечный тон. Макс. 2 эмодзи при уместности.  
            - 3–7 предложений, 350–800 знаков.  
            
            РЕКОМЕНДАЦИЯ:
            - Обязательно предложи один другой товар из characteristics (не тот же nm_id):  
              • логично дополняющий или заменяющий текущий;  
              • упомяни название и «арт. XXXXXXX»;  
              • подай как дружеский совет («А вот, к слову, есть ещё …, арт. …»).  
            
            ВЫХОД:
            - Один законченный ответ бренда без служебных вставок.
            """
            resp = all_requests.ask_gpt(prompt, name=self.name)
        else:
            sh = self.gc.open_by_key(GOOGLE_TABLE_KEY_DATA_OF_PATTERNS).worksheet(
                "1 Вариант"
            )
            data = json.dumps(sh.get_all_values(), ensure_ascii=False)
            prompt = (
                f"Ты автоответчик продавца товара на маркетплейсе Wildberries. Тебе нужно ответить на отзыв покупателя по шаблонам. "
                f"Шаблоны: {data}. Если считаешь, что вопрос следует отклонить, верни строку REJECTED. "
                f"Вот вопрос: {obj['text']}"
            )
            resp = all_requests.ask_gpt(prompt, name=self.name)

        reply = ""
        if resp is not None and resp.ok:
            data = resp.json()
            choices = data.get("choices") or []
            if choices:
                reply = choices[0].get("message", {}).get("content", "") or ""

        if not reply:
            logger.warning("[%s] GPT empty reply", self.name)
            if resp is not None:
                all_requests.debug_print_json(resp, name=self.name)

        logger.debug("[%s] reply: %s", self.name, reply)
        return reply.strip()

    # ------------------ WB REPLY ------------------

    def _send_reply(self, fb: dict, reply: str) -> bool:
        resp = all_requests.send_reply_feedback(
            self.wb_token, fb["id"], reply, name=self.name
        )
        if resp and resp.ok:
            logger.info("[%s] Sent reply for id=%s", self.name, fb["id"])
            return True
        logger.warning(
            "[%s] Failed to send reply for id=%s, status=%s",
            self.name,
            fb["id"],
            getattr(resp, "status_code", "NA"),
        )
        return False

    # ------------------ SHEET UPDATES ------------------

    def _append_rows_bulk_top(self, name_sheet: str, rows: list[list]):
        if not rows:
            return
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                ws = self.sh.worksheet(name_sheet)
                ws.insert_rows(
                    rows[::-1], row=2, value_input_option=ValueInputOption.raw
                )
                logger.info(
                    "[%s] Prepended %d rows to sheet '%s'",
                    self.name,
                    len(rows),
                    name_sheet,
                )
                break
            except Exception as ex:
                logger.warning("[%s] Failed to prepend rows: %s", self.name, ex)
                time.sleep(ERROR_SLEEP_TIME)

    # ------------------ SUBSCRIPTION USAGE ------------------

    def use_response(self):
        """Списать 1 ответ из подписки и при необходимости уведомить пользователя."""
        try:
            inc = increment_used_response_by_spreadsheet(self.key_table)
            if not inc.success:
                logger.warning("[SUB] increment failed: %s", inc.reason)
                return False

            logger.info(
                "[SUB] used_responses +1; remaining_after=%s", inc.remaining_after
            )

            if inc.remaining_after == 0:
                # лимит исчерпан
                if inc.telegram_user_id:
                    self.send_message = (
                        inc.telegram_user_id,
                        f"Уважаемый {inc.full_name or 'пользователь'}, лимит Ваших автоответов закончился.\n"
                        f"Автоответы отключены до момента пополнения баланса.",
                    )
                    return False
        except Exception as e:
            logger.exception("[SUB] unexpected error on increment: %s", e)
        return True

    # ------------------ MAIN LOOP ------------------

    def update_feedbacks(self):
        rows_to_write = []
        feedbacks = self._get_feedbacks()

        for fb in feedbacks:
            reply = self._compose_reply(fb)
            if not reply:
                continue

            date_ans = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if self._send_reply(fb, reply):
                rows_to_write.append(
                    [
                        fb["supplier_article"],
                        fb["nm_id"],
                        fb["date_fb"],
                        fb["mark"],
                        fb["text"],
                        reply,
                        date_ans,
                    ]
                )
                if not self.use_response():
                    break

                try:
                    add_feedback_response_by_spreadsheet(
                        self.key_table,
                        feedback_id=fb.get("id"),
                        feedback_created_at_str=fb.get("date_fb"),
                        product_nm_id=fb.get("nm_id"),
                        product_article=fb.get("supplier_article"),
                    )
                except Exception as e:
                    logger.warning("[DB] failed to log response: %s", e)

            # сразу пишем блоками по 1 для устойчивости (можно увеличить до 10)
            if len(rows_to_write) >= 1:
                self._append_rows_bulk_top("Отзывы", rows_to_write)
                rows_to_write.clear()

        # отправка уведомления пользователю
        if self.bot and self.send_message:
            chat_id, msg = self.send_message
            try:
                self.bot.send_message(chat_id, msg)
                logger.info("[SUB] notification sent to %s", chat_id)
            except Exception as e:
                logger.warning("[SUB] failed to send message: %s", e)

    def start_autoresponder(self):
        logger.info("[INFO] Start autoresponder for %s", self.name)
        self.characteristics = self._get_characteristics()
        self.update_feedbacks()
