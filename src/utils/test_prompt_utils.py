import datetime
import json
from logging import getLogger
from typing import Dict

import requests

from src.config import settings

logger = getLogger(__name__)


def get_cards(
    token: str,
    limit: int,
    nm_id: int | None,
    updated_at: str | None,
):
    cursor = {"limit": limit}
    if nm_id is not None:
        cursor["nmID"] = nm_id
        logger.info(f"Установлен cursor nmID: {nm_id}")
    if updated_at is not None:
        cursor["updatedAt"] = updated_at
        logger.info(f"Установлен cursor updatedAt: {updated_at}")

    body = {
        "settings": {
            "cursor": cursor,
            "sort": {"ascending": False},
            "filter": {
                "textSearch": "",
                "withPhoto": -1,  # все карточки (и с фото, и без)
                "allowedStatuses": [],
                "objectIDs": [],
                "brandNames": [],
                "tagIDs": [],
            },
        }
    }

    logger.info(f"Отправка запроса get_cards с limit={limit}")
    response = requests.post(
        "https://content-api.wildberries.ru/content/v2/get/cards/list",
        headers={"Authorization": token, "Content-Type": "application/json"},
        json=body,
    )
    logger.info(f"Получен ответ get_cards: статус {response.status_code}")
    return response


def get_characteristics(token):
    logger.info(f"Начало получения характеристик товаров")
    characteristics: Dict[str, Dict[str, str]] = {}
    limit = 100
    nm_id = None
    updated_at = None
    cutoff = (datetime.datetime.now() - datetime.timedelta(days=90)).strftime(
        "%Y-%m-%d"
    )
    logger.info(f"Cutoff дата для фильтрации: {cutoff}")

    cards_processed = 0
    while True:
        resp = get_cards(
            token,
            limit,
            nm_id,
            updated_at,
        )
        if resp is None or not resp.ok:
            logger.warning("get_cards failed")
            break

        result = resp.json()
        total_cnt = result.get("cursor", {}).get("total", 0)
        logger.info(f"Всего найдено карточек: {total_cnt}")

        if total_cnt == 0:
            logger.info("Нет карточек для обработки")
            break

        batch_cards = result.get("cards", [])
        logger.info(f"Получено карточек в текущей партии: {len(batch_cards)}")

        for card in batch_cards:
            if card.get("updatedAt", "")[:10] <= cutoff:
                logger.debug(f"Карточка {card.get('nmID')} пропущена по cutoff дате")
                continue
            nm_id = card.get("nmID")
            if not nm_id:
                logger.warning(f"Карточка без nmID: {card}")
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

            cards_processed += 1

        if total_cnt < limit:
            logger.info(
                f"Достигнут конец списка карточек, обработано всего: {cards_processed}"
            )
            break

        nm_id = result["cursor"].get("nmID")
        updated_at = result["cursor"].get("updatedAt")
        logger.info(f"Следующий курсор: nmID={nm_id}, updatedAt={updated_at}")

    logger.info(f"Всего получено характеристик для {len(characteristics)} товаров")
    return characteristics


def get_feedbacks(token: str):
    logger.info("Начало получения отзывов")
    rows = []
    res = requests.get(
        "https://feedbacks-api.wildberries.ru/api/v1/feedbacks",
        headers={"Authorization": token},
        params={"isAnswered": "true", "take": 100, "skip": 0},
    )

    if res is None or not res.ok:
        logger.warning("get_feedbacks failed")
        return []

    data = res.json().get("data", {})
    feedbacks = data.get("feedbacks", [])
    logger.info(f"Получено отзывов: {len(feedbacks)}")

    processed_feedbacks = 0
    for fb in feedbacks:
        total_text = ""
        has_comment = (
            bool(fb.get("pros")) or bool(fb.get("cons")) or bool(fb.get("text"))
        )
        if not has_comment:
            logger.debug(f"Отзыв {fb.get('id')} пропущен - нет комментария")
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
            logger.debug(f"Отзыв {fb.get('id')} пропущен - пустой итоговый текст")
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
        processed_feedbacks += 1

    logger.info(f"Обработано отзывов с комментариями: {processed_feedbacks}")
    return rows


def ask_gpt(prompt: str):
    """
    Вызов OpenAI Chat Completions
    """
    logger.info("Отправка запроса к OpenAI API")

    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
        "OpenAI-Organization": settings.openai_org,
        "OpenAI-Project": settings.openai_project,
    }

    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers=headers,
        json={
            "model": "gpt-4o-mini",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        },
    )

    logger.info(f"Получен ответ от OpenAI: статус {resp.status_code}")
    return resp


def _compose_reply(token, fb_obj, prompt) -> str:
    logger.info(f"Начало генерации ответа для отзыва {fb_obj.get('id')}")

    characteristics = get_characteristics(token)
    logger.info(f"Получено характеристик для генерации ответа: {len(characteristics)}")

    """Генерация ответа. Возвращён оригинальный PROMPT с бренд-тоном."""
    prompt = f"""
    Ты — живой, человечный и немного ироничный представитель бренда, который продаёт товары на маркетплейсе. 
    Ты отвечаешь на отзывы покупателей.

    ВХОД:
    - text={fb_obj["text"]} — текст отзыва (НЕ цитируй и НЕ пересказывай его в ответе).  
    - mark={fb_obj["mark"]} — оценка 1–5.  
    - user_name={fb_obj["user_name"]} — имя клиента (может быть пустым/странным).  
    - subject_name={fb_obj["subject_name"]} — название основного товара.  
    - nm_id={fb_obj["nm_id"]} — артикул основного товара.  
    - characteristics={json.dumps(characteristics, ensure_ascii=False)} — словарь других наших товаров вида:
    {{Артикул: {{Название характеристики: значение характеристики, ...}} }}   

    {prompt}
    """

    logger.debug(f"Сформированный промпт для GPT: {prompt[:500]}...")
    resp = ask_gpt(prompt)

    reply = ""
    if resp is not None and resp.ok:
        data = resp.json()
        choices = data.get("choices") or []
        if choices:
            reply = choices[0].get("message", {}).get("content", "") or ""
            logger.info(f"Успешно получен ответ от GPT, длина: {len(reply)} символов")
    else:
        logger.warning("GPT empty reply или ошибка запроса")

    logger.debug("reply: %s", reply)
    return reply.strip()
