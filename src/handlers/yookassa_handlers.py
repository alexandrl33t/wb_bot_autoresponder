from datetime import datetime, timezone
import logging

from telegram import Update
from telegram.ext import ContextTypes
from src.utils.database import get_db_session
from src.keyboards.main import MainKeyboards
from database.models import (
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
    User,
    Payment,
)

logger = logging.getLogger(__name__)


async def precheckout_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение готовности к оплате"""
    query = update.pre_checkout_query
    await query.answer(ok=True)


async def process_successful_payment(
    update: Update, context: ContextTypes.DEFAULT_TYPE
):
    """Обработка успешного платежа:
    - активирует/обновляет подписку под купленный пакет;
    - создаёт запись в payments.
    """
    payment_info = update.message.successful_payment
    user = update.effective_user

    # Telegram присылает сумму в наименьших единицах (копейки/центы)
    amount_minor = payment_info.total_amount  # int (копейки)
    amount_major = amount_minor / 100  # только для вывода
    currency = payment_info.currency
    payload = (
        payment_info.invoice_payload
    )  # ожидаем: pack_500 / pack_3000 / pack_5000 / pack_20000

    logger.info(
        "✅ Успешный платеж: user=%s (%s), сумма=%.2f %s, payload=%s",
        user.full_name,
        user.id,
        amount_major,
        currency,
        payload,
    )

    db = get_db_session()
    try:
        # 1) Применяем пакет к подписке (вернём саму Subscription)
        sub = await _apply_paid_pack(db, telegram_user_id=user.id, payload=payload)
        if not sub:
            await update.message.reply_text(
                "❌ Ошибка при обработке платежа. Обратитесь в поддержку.",
                reply_markup=MainKeyboards.get_main_menu_keyboard(),
            )
            return

        # 2) Фиксируем платёж в БД
        try:
            _create_payment_record(db, sub.id, amount_minor, currency, payment_info)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to create payment record")

        # 3) Ответ пользователю
        await update.message.reply_text(
            f"🎉 Спасибо за оплату!\n\n"
            f"Пакет: {payload}\n"
            f"Сумма: {amount_major} {currency}\n\n"
            f"✅ Ответы зачислены на Ваш счет!",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )

    except Exception:
        logger.exception("Error processing payment")
        await update.message.reply_text(
            "❌ Произошла ошибка при обработке платежа. Обратитесь в поддержку.",
            reply_markup=MainKeyboards.get_main_menu_keyboard(),
        )
    finally:
        try:
            db.close()
        except Exception:
            pass


def _create_payment_record(
    db, subscription_id, amount_minor, currency, payment_info
) -> None:
    """
    Создать запись в payments из SuccessfulPayment:
    - amount: в МЛАДШИХ единицах (копейки)
    - currency: код валюты
    - provider: 'telegram'
    - external_id: provider_payment_charge_id
    - paid_at: текущее время
    - telegram_*: из SuccessfulPayment
    """
    p = Payment(
        subscription_id=subscription_id,
        amount=int(amount_minor),
        currency=currency,
        provider="telegram",
        external_id=getattr(payment_info, "provider_payment_charge_id", None),
        paid_at=datetime.now(timezone.utc),
        telegram_payment_charge_id=getattr(
            payment_info, "telegram_payment_charge_id", None
        ),
        telegram_payment_provider_charge_id=getattr(
            payment_info, "provider_payment_charge_id", None
        ),
    )
    db.add(p)
    logger.info(
        "Payment saved: sub_id=%s amount=%s %s external_id=%s",
        subscription_id,
        amount_minor,
        currency,
        p.external_id,
    )


async def _apply_paid_pack(
    db, telegram_user_id: int, payload: str
) -> Subscription | None:
    """
    Применяет покупку пакета ответов:
    - type=PAID, status=ACTIVE
    - free_responses_limit=<куплено>, used_responses=0
    Возвращает подписку (созданную/обновлённую) либо None.
    """
    try:
        pack_map = {
            "pack_500": 500,
            "pack_3000": 3000,
            "pack_5000": 5000,
            "pack_20000": 20000,
        }
        if payload not in pack_map:
            logger.warning("Unknown payload: %s", payload)
            return None

        pack_count = pack_map[payload]

        user = db.query(User).filter(User.telegram_user_id == telegram_user_id).first()
        if not user:
            logger.warning("User not found (telegram_user_id=%s)", telegram_user_id)
            return None

        # Возьмём последнюю подписку пользователя, если есть
        sub = (
            db.query(Subscription)
            .filter(Subscription.user_id == user.id)
            .order_by(Subscription.created_at.desc())
            .first()
        )

        if not sub:
            sub = Subscription(user_id=user.id)

        sub.subscription_type = SubscriptionType.PAID
        sub.status = SubscriptionStatus.ACTIVE
        free_responses = sub.free_responses_limit - sub.used_responses
        sub.free_responses_limit = pack_count + free_responses
        sub.used_responses = 0

        db.add(sub)
        db.commit()
        db.refresh(sub)

        logger.info(
            "Subscription updated: user_id=%s -> PAID/ACTIVE, limit=%s, used=0",
            user.id,
            pack_count,
        )
        return sub

    except Exception:
        db.rollback()
        logger.exception("Failed to apply paid pack")
        return None
