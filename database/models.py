import os
import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, List

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    String,
    Text,
    BigInteger,
    Integer,
    ForeignKey,
    Index,
    func,
    MetaData,
)
from sqlalchemy.dialects.postgresql import UUID, TIMESTAMP
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator, LargeBinary

load_dotenv()

fernet_key = os.getenv("FERNET_KEY")


# ---------- Enums ----------
class SubscriptionType(str, Enum):
    FREE = "free"
    PAID = "paid"


class SubscriptionStatus(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUNDED = "refunded"


# ---------- Crypto ----------
class EncryptedString(TypeDecorator):
    impl = LargeBinary
    cache_ok = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fernet = Fernet(fernet_key.encode())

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


convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


# ---------- База и общий миксин ----------
class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=convention)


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

    telegram_user_id: Mapped[int] = mapped_column(
        BigInteger, nullable=False, unique=True, index=True
    )
    telegram_username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)

    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Связи
    cabinets: Mapped[List["Cabinet"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    subscriptions: Mapped[List["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


# ---------- Кабинеты (теперь имеют ссылку на подписку через sub_id) ----------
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

    # ссылка на подписку
    sub_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    only_for_comments: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    # Связи
    user: Mapped["User"] = relationship(back_populates="cabinets")
    subscription: Mapped[Optional["Subscription"]] = relationship(
        back_populates="cabinets", foreign_keys=[sub_id]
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

    user: Mapped["User"] = relationship(back_populates="subscriptions")
    # Новая обратная связь: какие кабинеты "подписаны" на эту подписку
    cabinets: Mapped[List["Cabinet"]] = relationship(
        back_populates="subscription", cascade="save-update"
    )

    __table_args__ = (Index("ix_subscriptions_user", "user_id"),)

    @property
    def remaining_responses(self) -> int:
        return max(0, (self.free_responses_limit or 0) - (self.used_responses or 0))

    @property
    def is_active_effective(self) -> bool:
        if self.status != SubscriptionStatus.ACTIVE:
            return False
        return self.remaining_responses > 0

    def use_response(self) -> bool:
        """Списать 1 ответ (только если подписка эффективна)."""
        if self.is_active_effective:
            self.used_responses += 1
            return True
        return False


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

    provider: Mapped[Optional[str]] = mapped_column(
        String(50)
    )  # "telegram", "stripe", "yookassa"
    external_id: Mapped[Optional[str]] = mapped_column(
        String(255)
    )  # id чека у провайдера
    paid_at: Mapped[Optional[datetime]] = mapped_column(TIMESTAMP(timezone=True))

    telegram_payment_charge_id: Mapped[Optional[str]] = mapped_column(String(255))
    telegram_payment_provider_charge_id: Mapped[Optional[str]] = mapped_column(
        String(255)
    )

    subscription: Mapped["Subscription"] = relationship()

    __table_args__ = (Index("ix_payments_subscription", "subscription_id"),)


# ---------- Логи ответов ----------
class ResponseLog(TimestampedMixin, Base):
    __tablename__ = "responses"

    # к какой подписке и кабинету относится расход
    sub_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("subscriptions.id", ondelete="SET NULL"),
        nullable=True,
    )
    cabinet_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cabinets.id", ondelete="CASCADE"),
        nullable=False,
    )

    # мета из WB
    feedback_id: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )  # не FK
    feedback_created_at: Mapped[Optional[datetime]] = mapped_column(
        TIMESTAMP(timezone=True)
    )
    product_nm_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    product_article: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # связи
    cabinet: Mapped["Cabinet"] = relationship()
    subscription: Mapped[Optional["Subscription"]] = relationship()

    __table_args__ = (
        Index("ix_responses_cabinet", "cabinet_id"),
        Index("ix_responses_sub", "sub_id"),
        Index("ix_responses_created_at", "created_at"),
    )


class Prompt(TimestampedMixin, Base):
    __tablename__ = "prompts"

    prompt: Mapped[str] = mapped_column(Text, nullable=False)
