import random

from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ContextTypes, ConversationHandler

from database.models import Prompt
from src.services.user_service import UserService
from src.states import TEST_PROMPT_WAIT_INPUT
from src.utils.database import get_db_session
from src.utils.test_prompt_utils import get_feedbacks, _compose_reply


async def start_prompt_test(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало тестирования промпта"""
    await update.message.reply_text(
        "Отправьте текст промпта, который хотите протестировать.",
    )
    return TEST_PROMPT_WAIT_INPUT


async def handle_prompt_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_prompt = update.message.text
    context.user_data["test_prompt"] = user_prompt

    tg_user = update.effective_user

    # ---- БЕРЁМ ПОЛЬЗОВАТЕЛЯ И ЕГО КАБИНЕТЫ ----
    db = get_db_session()
    user_service = UserService(db)
    user = user_service.get_user(tg_user.id)
    if not user:
        await update.message.reply_text("❌ Пользователь не найден в базе.")
        return ConversationHandler.END

    cabinets = user_service.get_user_cabinets(user.id)

    if not cabinets:
        await update.message.reply_text("❌ У вас нет активных кабинетов для теста.")
        return ConversationHandler.END

    # ---- СОБИРАЕМ ВСЕ ФИДБЕКИ СО ВСЕХ КАБИНЕТОВ ----
    for cabinet in cabinets:
        if not cabinet.wb_token:
            continue

        feedbacks = get_feedbacks(cabinet.wb_token)
        if feedbacks:
            fb_obj = random.choice(feedbacks)
            generated_reply = _compose_reply(
                token=cabinet.wb_token,
                fb_obj=fb_obj,
                prompt=user_prompt,
            )
            keyboard = InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "✔ Применить промт", callback_data="apply_prompt"
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "🔁 Попробовать другой", callback_data="retry_prompt"
                        ),
                    ],
                    [
                        InlineKeyboardButton(
                            "❌ Отмена", callback_data="cancel_prompt"
                        ),
                    ],
                ]
            )
            text = f"📝 *Случайный отзыв*\n\n{fb_obj['text']}"
            await update.message.reply_text(text, parse_mode="Markdown")
            text = (
                f"📝 *Сгенерированный ответ по случайному отзыву*\n\n{generated_reply}"
            )
            await update.message.reply_text(
                text, reply_markup=keyboard, parse_mode="Markdown"
            )
            return
    await update.message.reply_text(
        "❌ Не удалось получить ни одного фидбека из ваших кабинетов."
    )
    return ConversationHandler.END


async def callback_apply_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Сохранить промпт в БД"""
    query = update.callback_query
    await query.answer()

    db = get_db_session()
    prompt_text = context.user_data.get("test_prompt")

    if prompt_text:
        new_prompt = Prompt(prompt=prompt_text)
        db.add(new_prompt)
        db.commit()

        await query.edit_message_text("Промпт сохранён! 🎉")
    else:
        await query.edit_message_text("Ошибка при получении текста...")
    return ConversationHandler.END


async def callback_retry_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Открыть ввод промпта заново"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("Отправьте новый промпт:")
    return TEST_PROMPT_WAIT_INPUT


async def callback_cancel_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Вернуться в главное меню"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("Отменено. Возвращаемся в главное меню.")
    return ConversationHandler.END
