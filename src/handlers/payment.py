from telegram import Update, LabeledPrice
from telegram.ext import ContextTypes
from src.keyboards.main import MainKeyboards, PaymentKeyboards
from src.services.user_service import UserService
from src.database.connection import get_db_session
from src.config import settings
import logging

logger = logging.getLogger(__name__)


async def handle_buy_responses(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать пакеты ответов"""
    text = "📦 *Пакеты ответов*\n\nВыберите подходящий пакет:"

    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=PaymentKeyboards.get_response_packs_keyboard(),
    )


async def handle_buy_subscription(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать подписки"""
    text = "📅 *Подписки*\n\nВыберите подходящую подписку:"

    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=PaymentKeyboards.get_subscription_keyboard(),
    )


async def handle_pack_100(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка покупки пакета 100 ответов"""
    prices = [LabeledPrice("100 ответов", 2000 * 100)]  # в копейках
    await update.message.reply_invoice(
        title="Пакет 100 ответов",
        description="100 автоматических ответов на отзывы",
        payload="pack_100",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_pack_500(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка покупки пакета 500 ответов"""
    prices = [LabeledPrice("500 ответов", 8000 * 100)]
    await update.message.reply_invoice(
        title="Пакет 500 ответов",
        description="500 автоматических ответов на отзывы",
        payload="pack_500",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_pack_1000(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка покупки пакета 1000 ответов"""
    prices = [LabeledPrice("1000 ответов", 15000 * 100)]
    await update.message.reply_invoice(
        title="Пакет 1000 ответов",
        description="1000 автоматических ответов на отзывы",
        payload="pack_1000",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_sub_1m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка подписки на 1 месяц"""
    prices = [LabeledPrice("Подписка на 1 месяц", 3000 * 100)]
    await update.message.reply_invoice(
        title="Подписка на 1 месяц",
        description="Безлимитные ответы на отзывы на 1 месяц",
        payload="sub_1m",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


async def handle_sub_3m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка подписки на 3 месяца"""
    prices = [LabeledPrice("Подписка на 3 месяца", 7500 * 100)]
    await update.message.reply_invoice(
        title="Подписка на 3 месяца",
        description="Безлимитные ответы на отзывы на 3 месяца",
        payload="sub_3m",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


async def handle_sub_12m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка подписки на 12 месяцев"""
    prices = [LabeledPrice("Подписка на 12 месяцев", 30000 * 100)]
    await update.message.reply_invoice(
        title="Подписка на 12 месяцев",
        description="Безлимитные ответы на отзывы на 12 месяцев",
        payload="sub_12m",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


async def handle_payment_type_selection(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    """Обработка выбора типа оплаты"""
    text = (
        "💳 *Выберите тип оплаты*\n\n"
        "• Пакеты ответов — фиксированное количество ответов\n"
        "• Подписка — безлимитные ответы на период"
    )

    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=MainKeyboards.get_payment_type_keyboard(),
    )
