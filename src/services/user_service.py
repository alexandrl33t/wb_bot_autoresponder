from typing import Optional, List
from sqlalchemy.orm import Session
from src.models.database import (
    User,
    Cabinet,
    Subscription,
    SubscriptionType,
    SubscriptionStatus,
)
from src.config import settings
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)


class UserService:
    """Сервис для работы с пользователями"""

    def __init__(self, db: Session):
        self.db = db

    def get_or_create_user(
        self, telegram_user_id: int, full_name: str, username: Optional[str] = None
    ) -> User:
        """Получить или создать пользователя"""
        user = (
            self.db.query(User)
            .filter(User.telegram_user_id == telegram_user_id)
            .first()
        )

        if not user:
            user = User(
                telegram_user_id=telegram_user_id,
                full_name=full_name,
                telegram_username=username,
            )
            self.db.add(user)
            self.db.flush()  # Получаем ID

            logger.info(f"Created new user: {user.id} ({full_name})")
        else:
            # Обновляем данные если изменились
            if user.full_name != full_name:
                user.full_name = full_name
            if user.telegram_username != username:
                user.telegram_username = username
            self.db.commit()

        return user

    def get_user(self, telegram_user_id: int) -> Optional[User]:
        """Получить пользователя по Telegram ID"""
        return (
            self.db.query(User)
            .filter(User.telegram_user_id == telegram_user_id)
            .first()
        )

    def get_user_cabinets(self, user_id: int) -> List[Cabinet]:
        """Получить кабинеты пользователя"""
        return (
            self.db.query(Cabinet)
            .filter(Cabinet.user_id == user_id, Cabinet.is_active == True)
            .all()
        )

    def get_user_subscription(self, user_id: int) -> Optional[Subscription]:
        """Получить активную подписку пользователя"""
        return (
            self.db.query(Subscription)
            .filter(
                Subscription.user_id == user_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
            .first()
        )

    def check_user_access(self, user_id: int) -> dict:
        """Проверить доступ пользователя к ответам"""
        subscription = self.get_user_subscription(user_id)

        if not subscription:
            # Создаем бесплатную подписку
            subscription = Subscription(
                user_id=user_id,
                subscription_type=SubscriptionType.FREE,
                status=SubscriptionStatus.ACTIVE,
                free_responses_limit=settings.free_responses_limit,
                used_responses=0,
            )
            self.db.add(subscription)
            self.db.commit()
            return {
                "has_access": True,
                "message": "Доступ разрешен",
                "remaining_responses": subscription.remaining_responses,
                "subscription_type": subscription.subscription_type,
            }

        if not subscription.is_active_effective:
            return {
                "has_access": False,
                "message": "Подписка неактивна",
                "remaining_responses": 0,
            }

        remaining = subscription.remaining_responses

        if subscription.subscription_type == SubscriptionType.FREE and remaining <= 0:
            return {
                "has_access": False,
                "message": "Исчерпан лимит бесплатных ответов",
                "remaining_responses": 0,
            }

        return {
            "has_access": True,
            "message": "Доступ разрешен",
            "remaining_responses": remaining,
            "subscription_type": subscription.subscription_type,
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
