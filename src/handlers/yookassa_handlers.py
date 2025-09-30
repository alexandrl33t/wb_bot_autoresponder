from telegram import LabeledPrice, Update
from telegram.ext import ContextTypes
import logging
from src.config import TELEGRAM_PROVIDER_TOKEN

logger = logging.getLogger(__name__)


# --- Хэндлеры тарифов через sendInvoice ---
async def handle_sub_1m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prices = [LabeledPrice("Подписка на 1 месяц", 3000 * 100)]  # в копейках
    await update.message.reply_invoice(
        title="Подписка на 1 месяц",
        description="Доступ к WB Autoresponder Bot на 1 месяц",
        payload="sub_1m",
        provider_token=TELEGRAM_PROVIDER_TOKEN,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


async def handle_sub_3m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prices = [LabeledPrice("Подписка на 3 месяца", 7500 * 100)]
    await update.message.reply_invoice(
        title="Подписка на 3 месяца",
        description="Доступ к WB Autoresponder Bot на 3 месяца",
        payload="sub_3m",
        provider_token=TELEGRAM_PROVIDER_TOKEN,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


async def handle_sub_12m(update: Update, context: ContextTypes.DEFAULT_TYPE):
    prices = [LabeledPrice("Подписка на 12 месяцев", 30000 * 100)]
    await update.message.reply_invoice(
        title="Подписка на 12 месяцев",
        description="Доступ к WB Autoresponder Bot на 12 месяцев",
        payload="sub_12m",
        provider_token=TELEGRAM_PROVIDER_TOKEN,
        currency="RUB",
        prices=prices,
        start_parameter="subscription",
    )


# --- Подтверждение готовности к оплате (обязательно для Telegram) ---
async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.pre_checkout_query
    await query.answer(ok=True)  # без этого платеж не пройдет!


# --- Обработка успешного платежа ---
async def process_successful_payment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    payment_info = update.message.successful_payment
    user = update.effective_user

    amount = payment_info.total_amount / 100
    currency = payment_info.currency
    payload = payment_info.invoice_payload

    logger.info(
        "✅ Успешный платеж: user=%s (%s), сумма=%.2f %s, тариф=%s",
        user.full_name,
        user.id,
        amount,
        currency,
        payload,
    )

    await update.message.reply_text(
        f"🎉 Спасибо за оплату!\n\n"
        f"Тариф: {payload}\n"
        f"Сумма: {amount} {currency}\n\n"
        f"Подписка активирована ✅"
    )
