from telegram import Update, LabeledPrice
from telegram.ext import ContextTypes
from src.keyboards.main import MainKeyboards, PaymentKeyboards
from src.config import settings
import logging

logger = logging.getLogger(__name__)


# ===== Кнопка "Купить ответы" =====
async def handle_buy_responses(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать клавиатуру выбора пакетов ответов"""
    text = "📦 *Пакеты ответов*\n\nВыберите подходящий пакет:"
    await update.message.reply_text(
        text,
        parse_mode="Markdown",
        reply_markup=PaymentKeyboards.get_response_packs_keyboard(),
    )


# ===== Обработчики по пакетам =====
async def handle_pack_500(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пакет 500 ответов — 1000 ₽"""
    prices = [LabeledPrice("500 ответов", 1000 * 100)]  # в копейках
    await update.message.reply_invoice(
        title="Пакет 500 ответов",
        description="500 автоматических ответов на отзывы",
        payload="pack_500",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_pack_3000(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пакет 3000 ответов — 4500 ₽"""
    prices = [LabeledPrice("3000 ответов", 4500 * 100)]
    await update.message.reply_invoice(
        title="Пакет 3000 ответов",
        description="3000 автоматических ответов на отзывы",
        payload="pack_3000",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_pack_5000(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пакет 5000 ответов — 6000 ₽"""
    prices = [LabeledPrice("5000 ответов", 6000 * 100)]
    await update.message.reply_invoice(
        title="Пакет 5000 ответов",
        description="5000 автоматических ответов на отзывы",
        payload="pack_5000",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


async def handle_pack_20000(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пакет 20000 ответов — 15000 ₽"""
    prices = [LabeledPrice("20000 ответов", 15000 * 100)]
    await update.message.reply_invoice(
        title="Пакет 20000 ответов",
        description="20000 автоматических ответов на отзывы",
        payload="pack_20000",
        provider_token=settings.telegram_provider_token,
        currency="RUB",
        prices=prices,
        start_parameter="responses_pack",
    )


# ===== Отмена =====
async def handle_payment_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена: возвращаем главное меню"""
    await update.message.reply_text(
        "Действие отменено.",
        reply_markup=MainKeyboards.get_main_menu_keyboard(),
    )
