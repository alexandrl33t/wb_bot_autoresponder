from telegram import Update
from telegram.ext import ContextTypes
from src.services.user_service import UserService
from src.services.subscription_service import SubscriptionService
from src.database.connection import get_db_session
from src.keyboards.main import MainKeyboards
from src.models.database import SubscriptionType, SubscriptionStatus
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение готовности к оплате"""
    query = update.pre_checkout_query
    await query.answer(ok=True)


async def process_successful_payment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    """Обработка успешного платежа"""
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

    db = get_db_session()
    try:
        user_service = UserService(db)
        subscription_service = SubscriptionService(db)

        # Получаем пользователя
        db_user = user_service.get_user(user.id)
        if not db_user:
            await update.message.reply_text(
                "❌ Пользователь не найден. Обратитесь в поддержку.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return

        # Обрабатываем платеж в зависимости от типа
        success = await process_payment_by_type(
            db, subscription_service, db_user.id, payload, amount, currency
        )

        if success:
            await update.message.reply_text(
                f"🎉 *Спасибо за оплату!*\n\n"
                f"Тариф: {payload}\n"
                f"Сумма: {amount} {currency}\n\n"
                f"✅ Подписка активирована!",
                parse_mode="Markdown",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
        else:
            await update.message.reply_text(
                "❌ Ошибка при обработке платежа. Обратитесь в поддержку.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )

    except Exception as e:
        logger.error(f"Error processing payment: {e}")
        await update.message.reply_text(
            "❌ Произошла ошибка при обработке платежа. Обратитесь в поддержку.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        db.close()


async def process_payment_by_type(
    db, subscription_service, user_id, payload, amount, currency
):
    """Обработать платеж в зависимости от типа"""
    try:
        if payload.startswith("pack_"):
            # Пакеты ответов
            if payload == "pack_100":
                return subscription_service.add_responses(
                    user_id, 100, amount, currency
                )
            elif payload == "pack_500":
                return subscription_service.add_responses(
                    user_id, 500, amount, currency
                )
            elif payload == "pack_1000":
                return subscription_service.add_responses(
                    user_id, 1000, amount, currency
                )

        elif payload.startswith("sub_"):
            # Подписки
            if payload == "sub_1m":
                return subscription_service.activate_subscription(
                    user_id, 30, amount, currency
                )
            elif payload == "sub_3m":
                return subscription_service.activate_subscription(
                    user_id, 90, amount, currency
                )
            elif payload == "sub_12m":
                return subscription_service.activate_subscription(
                    user_id, 365, amount, currency
                )

        return False

    except Exception as e:
        logger.error(f"Error processing payment by type: {e}")
        return False
