from typing import Optional, List, Dict, Any

import requests
from sqlalchemy.orm import Session
from src.models.database import (
    Cabinet,
    User,
    Subscription,
    SubscriptionType,
    SubscriptionStatus,
)
from src.services.google_sheets import GoogleSheetsClient
from src.config import settings
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class CabinetService:
    """Сервис для работы с кабинетами"""

    def __init__(self, db: Session):
        self.db = db
        self.sheets_client = GoogleSheetsClient(settings.google_service_account_json)

    def create_cabinet(
        self, user_id: int, legal_entity_name: str, wb_token: str
    ) -> Optional[Cabinet]:
        """Создать новый кабинет"""
        try:
            # Проверяем валидность токена (здесь должна быть реальная проверка)
            if not self._validate_wb_token(wb_token):
                return None

            # Создаем кабинет
            cabinet = Cabinet(
                user_id=user_id, legal_entity_name=legal_entity_name, wb_token=wb_token
            )
            self.db.add(cabinet)
            self.db.flush()  # Получаем ID

            # Создаем Google таблицу
            title = f"{legal_entity_name} — WB Автоответчик"
            spreadsheet, key, url = self.sheets_client.create_client_spreadsheet(
                title=title, anyone_can_read=True
            )

            # Настраиваем листы
            self.sheets_client.bootstrap_worksheets(spreadsheet)

            # Сохраняем данные таблицы
            cabinet.spreadsheet_key = key
            cabinet.spreadsheet_url = url or spreadsheet.url

            subscription = (
                self.db.query(Subscription)
                .filter(
                    Subscription.user_id == user_id,
                    Subscription.status == SubscriptionStatus.ACTIVE,
                    Subscription.cabinet_id.is_(None),
                )
                .order_by(Subscription.created_at.asc())
                .first()
            )

            if subscription:
                # Привязываем существующую активную подписку к новому кабинету
                subscription.cabinet_id = cabinet.id
            else:
                # Если нет свободной активной подписки — создаём бесплатную и тут же привязываем
                subscription = Subscription(
                    user_id=user_id,
                    cabinet_id=cabinet.id,
                    subscription_type=SubscriptionType.FREE,
                    status=SubscriptionStatus.ACTIVE,
                    free_responses_limit=settings.free_responses_limit,
                    used_responses=0,
                )
                self.db.add(subscription)

            self.db.commit()

            logger.info(f"Created cabinet: {cabinet.id} for user {user_id}")
            return cabinet

        except Exception as e:
            logger.error(f"Error creating cabinet: {e}")
            self.db.rollback()
            return None

    def get_cabinet(self, cabinet_id: int, user_id: int) -> Optional[Cabinet]:
        """Получить кабинет пользователя"""
        return (
            self.db.query(Cabinet)
            .filter(
                Cabinet.id == cabinet_id,
                Cabinet.user_id == user_id,
                Cabinet.is_active == True,
            )
            .first()
        )

    def get_user_cabinets(self, user_id: int) -> List[Cabinet]:
        """Получить все кабинеты пользователя"""
        return (
            self.db.query(Cabinet)
            .filter(Cabinet.user_id == user_id, Cabinet.is_active == True)
            .all()
        )

    def get_cabinet_info(self, cabinet: Cabinet) -> Dict[str, Any]:
        """Получить информацию о кабинете для отображения"""
        # Получаем подписку пользователя
        subscription = (
            self.db.query(Subscription)
            .filter(
                Subscription.user_id == cabinet.user_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.cabinet_id == cabinet.id,
            )
            .first()
        )

        if not subscription:
            subscription = (
                self.db.query(Subscription)
                .filter(
                    Subscription.user_id == cabinet.user_id,
                    Subscription.status == SubscriptionStatus.ACTIVE,
                )
                .first()
            )

        if not subscription:
            return {
                "legal_entity": cabinet.legal_entity_name,
                "remaining": "Подписка не найдена",
                "spreadsheet_url": cabinet.spreadsheet_url,
                "subscription_type": "none",
            }

        if subscription.subscription_type == SubscriptionType.FREE:
            remaining = f"{subscription.remaining_responses} бесплатных ответов"
        else:
            if subscription.valid_until:
                days_left = (subscription.valid_until - datetime.now()).days
                remaining = f"{days_left} дней до окончания"
            else:
                remaining = "Безлимитная подписка"

        return {
            "legal_entity": cabinet.legal_entity_name,
            "remaining": remaining,
            "spreadsheet_url": cabinet.spreadsheet_url,
            "subscription_type": subscription.subscription_type,
        }

    def _validate_wb_token(self, token: str) -> bool:
        """Проверить валидность WB токена"""
        if not token or len(token) < 10:
            return False

        url = "https://common-api.wildberries.ru/ping"
        headers = {
            "Authorization": token,
            "Accept": "application/json",
        }

        try:
            response = requests.get(url, headers=headers, timeout=10)
            return response.status_code == 200
        except requests.RequestException as e:
            logger.error(f"Ошибка проверки токена WB: {e}")
            return False

    def deactivate_cabinet(self, cabinet_id: int, user_id: int) -> bool:
        """Деактивировать кабинет"""
        cabinet = self.get_cabinet(cabinet_id, user_id)
        if not cabinet:
            return False

        cabinet.is_active = False
        self.db.commit()

        logger.info(f"Deactivated cabinet: {cabinet_id}")
        return True
