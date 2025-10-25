import uuid
from datetime import datetime, timedelta
from typing import Optional, List
from enum import Enum

from sqlalchemy import (
    Boolean,
    String,
    Text,
    BigInteger,
    Integer,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    Index,
    func,
)
from sqlalchemy.dialects.postgresql import UUID, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, LargeBinary
from cryptography.fernet import Fernet
from src.config import settings


class SubscriptionType(str, Enum):
    FREE = "free"
    PAID = "paid"


class SubscriptionStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


# ---------- Шифрование для чувствительных данных ----------
class EncryptedString(TypeDecorator):
    impl = LargeBinary
    cache_ok = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fernet = Fernet(settings.fernet_key.encode())

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            value = value.encode("utf-8")
        return self._fernet.encrypt(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        decrypted = self._fernet.decrypt(value)
        return decrypted.decode("utf-8")


# ---------- База и общий миксин ----------
class Base(DeclarativeBase):
    pass


class TimestampedMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


# ---------- Пользователи ----------
class User(TimestampedMixin, Base):
    __tablename__ = "users"

    # Telegram данные
    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False, unique=True, index=True
    )
    telegram_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)

    # Статус пользователя
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Связи
    cabinets: Mapped[List["Cabinet"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    subscriptions: Mapped[List["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


# ---------- Кабинеты (подключенные WB аккаунты) ----------
class Cabinet(TimestampedMixin, Base):
    __tablename__ = "cabinets"

    # Владелец кабинета
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Данные кабинета
    legal_entity_name: Mapped[str] = mapped_column(
        String(255), nullable=False
    )  # ИП/ООО название
    wb_token: Mapped[str] = mapped_column(
        EncryptedString, nullable=False
    )  # Зашифрованный токен

    # Google Sheets данные
    spreadsheet_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    spreadsheet_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Статус кабинета
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Связи
    user: Mapped["User"] = relationship(back_populates="cabinets")
    subscriptions: Mapped[List["Subscription"]] = relationship(
        back_populates="cabinet", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_cabinets_user", "user_id"),
        Index("ix_cabinets_active", "is_active"),
    )


# ---------- Подписки ----------
class Subscription(TimestampedMixin, Base):
    __tablename__ = "subscriptions"

    # Владелец подписки
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # Кабинет (опционально, может быть общая подписка)
    cabinet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cabinets.id", ondelete="CASCADE"), nullable=True
    )

    # Тип подписки
    subscription_type: Mapped[SubscriptionType] = mapped_column(
        String(20), nullable=False, default=SubscriptionType.FREE
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        String(20), nullable=False, default=SubscriptionStatus.ACTIVE
    )

    # Лимиты и сроки
    free_responses_limit: Mapped[int] = mapped_column(
        Integer, nullable=False, default=500
    )
    used_responses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    # Срок действия (для платных подписок)
    valid_until: Mapped[Optional[datetime]] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    # Платежные данные
    payment_amount: Mapped[Optional[int]] = mapped_column(
        Integer, nullable=True
    )  # в копейках
    payment_currency: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    payment_date: Mapped[Optional[datetime]] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    # Связи
    user: Mapped["User"] = relationship(back_populates="subscriptions")
    cabinet: Mapped[Optional["Cabinet"]] = relationship(back_populates="subscriptions")

    __table_args__ = (
        Index("ix_subscriptions_user", "user_id"),
        Index("ix_subscriptions_cabinet", "cabinet_id"),
        Index("ix_subscriptions_status", "status"),
        Index("ix_subscriptions_valid_until", "valid_until"),
    )

    @property
    def remaining_responses(self) -> int:
        """Оставшиеся бесплатные ответы"""
        return max(0, self.free_responses_limit - self.used_responses)

    @property
    def is_active(self) -> bool:
        """Активна ли подписка"""
        if self.status != SubscriptionStatus.ACTIVE:
            return False

        if self.subscription_type == SubscriptionType.FREE:
            return self.remaining_responses > 0

        if self.subscription_type == SubscriptionType.PAID:
            return self.valid_until is None or self.valid_until > datetime.now()

        return False

    def use_response(self) -> bool:
        """Использовать один ответ. Возвращает True если успешно"""
        if not self.is_active:
            return False

        if (
            self.subscription_type == SubscriptionType.FREE
            and self.remaining_responses <= 0
        ):
            return False

        self.used_responses += 1
        return True


# ---------- История платежей ----------
class Payment(TimestampedMixin, Base):
    __tablename__ = "payments"

    # Связанная подписка
    subscription_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Платежные данные
    amount: Mapped[int] = mapped_column(Integer, nullable=False)  # в копейках
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Telegram платеж
    telegram_payment_charge_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )
    telegram_payment_provider_charge_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )

    # Статус
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")

    # Связи
    subscription: Mapped["Subscription"] = relationship()

    __table_args__ = (
        Index("ix_payments_subscription", "subscription_id"),
        Index("ix_payments_status", "status"),
    )
