import uuid
from typing import Optional
from sqlalchemy.orm import Session
from src.models.database import (
    Subscription,
    SubscriptionType,
    SubscriptionStatus,
    Payment,
)
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class SubscriptionService:
    """Сервис для работы с подписками"""

    def __init__(self, db: Session):
        self.db = db

    def get_user_subscription(
        self, user_id: uuid.UUID, cabinet_id: Optional[uuid.UUID] = None
    ) -> Optional[Subscription]:
        q = self.db.query(Subscription).filter(
            Subscription.user_id == user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
        )
        if cabinet_id:
            sub = q.filter(Subscription.cabinet_id == cabinet_id).first()
            if sub:
                return sub
        # fallback: любая активная
        return q.first()

    def add_responses(
        self, user_id: int, responses_count: int, amount: int, currency: str
    ) -> bool:
        """Добавить пакет ответов к подписке"""
        try:
            subscription = self.get_user_subscription(user_id)

            if not subscription:
                # Создаем новую подписку
                subscription = Subscription(
                    user_id=user_id,
                    subscription_type=SubscriptionType.FREE,
                    status=SubscriptionStatus.ACTIVE,
                    free_responses_limit=0,
                    used_responses=0,
                )
                self.db.add(subscription)
                self.db.flush()

            # Добавляем ответы
            subscription.free_responses_limit += responses_count

            # Создаем запись о платеже
            payment = Payment(
                subscription_id=subscription.id,
                amount=amount,
                currency=currency,
                status="completed",
            )
            self.db.add(payment)

            self.db.commit()
            logger.info(f"Added {responses_count} responses to user {user_id}")
            return True

        except Exception as e:
            logger.error(f"Error adding responses: {e}")
            self.db.rollback()
            return False

    def activate_subscription(
        self, user_id: int, days: int, amount: int, currency: str
    ) -> bool:
        """Активировать подписку на определенный период"""
        try:
            subscription = self.get_user_subscription(user_id)

            if not subscription:
                # Создаем новую подписку
                subscription = Subscription(
                    user_id=user_id,
                    subscription_type=SubscriptionType.PAID,
                    status=SubscriptionStatus.ACTIVE,
                    free_responses_limit=0,
                    used_responses=0,
                )
                self.db.add(subscription)
                self.db.flush()
            else:
                # Обновляем существующую подписку
                subscription.subscription_type = SubscriptionType.PAID

            # Устанавливаем срок действия
            subscription.valid_until = datetime.now() + timedelta(days=days)
            subscription.payment_amount = amount
            subscription.payment_currency = currency
            subscription.payment_date = datetime.now()

            # Создаем запись о платеже
            payment = Payment(
                subscription_id=subscription.id,
                amount=amount,
                currency=currency,
                status="completed",
            )
            self.db.add(payment)

            self.db.commit()
            logger.info(f"Activated subscription for user {user_id} for {days} days")
            return True

        except Exception as e:
            logger.error(f"Error activating subscription: {e}")
            self.db.rollback()
            return False

    def check_subscription_status(self, user_id: int) -> dict:
        """Проверить статус подписки пользователя"""
        subscription = self.get_user_subscription(user_id)

        if not subscription:
            return {
                "has_access": False,
                "message": "Подписка не найдена",
                "remaining_responses": 0,
                "subscription_type": "none",
            }

        if not subscription.is_active_effective:
            return {
                "has_access": False,
                "message": "Подписка неактивна",
                "remaining_responses": 0,
                "subscription_type": subscription.subscription_type.value,
            }

        remaining = subscription.remaining_responses

        if subscription.subscription_type == SubscriptionType.FREE and remaining <= 0:
            return {
                "has_access": False,
                "message": "Исчерпан лимит бесплатных ответов",
                "remaining_responses": 0,
                "subscription_type": subscription.subscription_type.value,
            }

        return {
            "has_access": True,
            "message": "Доступ разрешен",
            "remaining_responses": remaining,
            "subscription_type": subscription.subscription_type.value,
            "valid_until": subscription.valid_until,
        }

    def use_response(self, user_id: int) -> bool:
        """Использовать один ответ"""
        subscription = self.get_user_subscription(user_id)

        if not subscription:
            return False

        success = subscription.use_response()
        if success:
            self.db.commit()

        return success

    def get_subscription_info(self, user_id: int) -> dict:
        """Получить информацию о подписке для отображения"""
        subscription = self.get_user_subscription(user_id)

        if not subscription:
            return {
                "type": "none",
                "status": "inactive",
                "remaining": 0,
                "valid_until": None,
            }

        if subscription.subscription_type == SubscriptionType.FREE:
            return {
                "type": "free",
                "status": "active" if subscription.is_active_effective else "inactive",
                "remaining": subscription.remaining_responses,
                "valid_until": None,
            }
        else:
            days_left = None
            if subscription.valid_until:
                delta = subscription.valid_until - datetime.now()
                days_left = max(0, delta.days)

            return {
                "type": "paid",
                "status": "active" if subscription.is_active_effective else "inactive",
                "remaining": "unlimited" if subscription.is_active_effective else 0,
                "valid_until": subscription.valid_until,
                "days_left": days_left,
            }

    def _has_any_free_subscription(self, user_id) -> bool:
        return (
            self.db.query(Subscription)
            .filter(
                Subscription.user_id == user_id,
                Subscription.subscription_type == SubscriptionType.FREE,
            )
            .first()
            is not None
        )
