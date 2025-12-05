from typing import Optional, List, Dict, Any
from datetime import datetime

import requests
from sqlalchemy.orm import Session

from database.models import (
    Cabinet,
    Subscription,
    SubscriptionType,
    SubscriptionStatus,
)
from src.services.google_sheets import GoogleSheetsClient
from src.config import settings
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
            # Проверяем валидность токена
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
            cabinet.spreadsheet_url = url or getattr(spreadsheet, "url", None)

            subscription = (
                self.db.query(Subscription)
                .filter(
                    Subscription.user_id == user_id,
                )
                .order_by(Subscription.created_at.desc())
                .first()
            )

            if subscription:
                cabinet.sub_id = subscription.id
            else:
                # Если активной подписки нет — создаем бесплатную и привязываем её
                subscription = Subscription(
                    user_id=user_id,
                    subscription_type=SubscriptionType.FREE,
                    status=SubscriptionStatus.ACTIVE,
                    free_responses_limit=settings.free_responses_limit,
                    used_responses=0,
                )
                self.db.add(subscription)
                self.db.flush()
                cabinet.sub_id = subscription.id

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
                Cabinet.is_active.is_(True),
            )
            .first()
        )

    def get_user_cabinets(self, user_id: int) -> List[Cabinet]:
        """Получить все активные кабинеты пользователя"""
        return self.db.query(Cabinet).filter(Cabinet.user_id == user_id).all()

    def get_cabinet_info(self, cabinet: Cabinet) -> Dict[str, Any]:
        """Получить информацию о кабинете для отображения"""
        # Берём подписку по привязке кабинета; если что — пытаемся найти активную у пользователя
        subscription: Optional[Subscription] = None
        if getattr(cabinet, "sub_id", None):
            subscription = (
                self.db.query(Subscription)
                .filter(Subscription.id == cabinet.sub_id)
                .first()
            )

        if not subscription:
            subscription = (
                self.db.query(Subscription)
                .filter(
                    Subscription.user_id == cabinet.user_id,
                    Subscription.status == SubscriptionStatus.ACTIVE,
                )
                .order_by(Subscription.created_at.desc())
                .first()
            )

        # Если подписки нет — отдаём «нулевые» данные, но не падаем
        if not subscription:
            return {
                "legal_entity": cabinet.legal_entity_name,
                "remaining": "0 ответов",
                "spreadsheet_url": cabinet.spreadsheet_url,
                "subscription_type": "none",
                "active": False,
            }

        remaining = f"{subscription.remaining_responses} ответов"

        return {
            "legal_entity": cabinet.legal_entity_name,
            "remaining": remaining,
            "spreadsheet_url": cabinet.spreadsheet_url,
            "subscription_type": subscription.subscription_type,
            "active": subscription.is_active_effective,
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

    def update_wb_token(self, cabinet_id: int, new_token: str) -> bool:
        """Обновить WB токен для кабинета"""
        try:
            # Валидация токена (опционально — ваш реальный GET на ping)
            if not self._validate_wb_token(new_token):
                return False

            cabinet: Cabinet | None = self.db.query(Cabinet).get(cabinet_id)
            if not cabinet:
                return False

            cabinet.wb_token = new_token
            self.db.add(cabinet)
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            raise

    def toggle_pause(self, cabinet_id: str) -> bool:
        """Переключить статус активности кабинета (Пауза / Возобновить)"""
        try:
            cabinet: Cabinet | None = (
                self.db.query(Cabinet).filter(Cabinet.id == cabinet_id).first()
            )

            if not cabinet:
                return False

            # Инвертируем флаг активности
            cabinet.is_active = not cabinet.is_active

            self.db.add(cabinet)
            self.db.commit()

            logger.info(
                f"Cabinet {cabinet_id} active state switched to {cabinet.is_active}"
            )

            return True

        except Exception as e:
            logger.error(f"Error toggling pause for cabinet {cabinet_id}: {e}")
            self.db.rollback()
            return False

    def toggle_comments(self, cabinet_id: str) -> bool:
        """Переключить режим ответа только на комментарии (on/off)."""
        try:
            cabinet: Cabinet | None = (
                self.db.query(Cabinet).filter(Cabinet.id == cabinet_id).first()
            )

            if not cabinet:
                return False

            # Инвертируем значение only_for_comments
            cabinet.only_for_comments = not cabinet.only_for_comments

            self.db.add(cabinet)
            self.db.commit()

            logger.info(
                f"Cabinet {cabinet_id} only_for_comments switched to {cabinet.only_for_comments}"
            )

            return True

        except Exception as e:
            logger.error(
                f"Error toggling only_for_comments for cabinet {cabinet_id}: {e}"
            )
            self.db.rollback()
            return False
