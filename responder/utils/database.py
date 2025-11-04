from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
import logging
import os
from typing import Optional, NamedTuple

from database.models import (
    Cabinet,
    Subscription,
    SubscriptionStatus,
    User,
)

logger = logging.getLogger(__name__)

database_url = os.environ["DATABASE_URL"]

# Создаем движок базы данных
engine = create_engine(
    database_url,
    poolclass=StaticPool
    if "sqlite" in database_url
    else None,  # StaticPool только для sqlite
    connect_args={"check_same_thread": False} if "sqlite" in database_url else {},
    echo=False,  # True — для детальной отладки SQL
)

# Создаем фабрику сессий
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Session:
    """Генератор сессии базы данных (FastAPI-style)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    """Получить сессию базы данных для прямого использования"""
    return SessionLocal()


class IncResult(NamedTuple):
    success: bool
    remaining_after: Optional[int]
    threshold_hit: bool  # True, если осталось ровно 0
    telegram_user_id: Optional[int]
    full_name: Optional[str]
    reason: Optional[str]


def _pick_active_subscription(
    db: Session, user_id, cab: Cabinet
) -> Optional[Subscription]:
    """
    Возвращает активную подписку для кабинета/пользователя по новой архитектуре:
    1) Если у кабинета задана sub_id и подписка ACTIVE — используем её.
    2) Иначе ищем любую ACTIVE-подписку пользователя (самую новую).
       Если нашли — при желании можно привязать её к кабинету (sub_id), чтобы кэшировать связь.
    """
    # 1) Подписка, привязанная к кабинету
    if cab.sub_id:
        sub = (
            db.query(Subscription)
            .filter(
                Subscription.id == cab.sub_id,
                Subscription.status == SubscriptionStatus.ACTIVE,
            )
            .first()
        )
        if sub:
            return sub

    # 2) Любая активная подписка пользователя (возьмем самую новую)
    sub = (
        db.query(Subscription)
        .filter(
            Subscription.user_id == user_id,
            Subscription.status == SubscriptionStatus.ACTIVE,
        )
        .order_by(Subscription.created_at.desc())
        .first()
    )
    if sub:
        try:
            # Привяжем к кабинету для ускорения дальнейших выборок
            cab.sub_id = sub.id
            db.add(cab)
            db.commit()
        except Exception:
            db.rollback()
            # не критично, просто логируем
            logger.debug("Failed to attach subscription to cabinet (sub_id backfill)")

    return sub


def increment_used_response_by_spreadsheet(
    spreadsheet_key: str,
    db: Optional[Session] = None,
) -> IncResult:
    """
    Атомарно +1 к used_responses у активной подписки, найденной по spreadsheet_key кабинета.
    Тип подписки НЕ учитывается.
    Возвращает остаток после инкремента и признак попадания в порог (10).
    Если остаток достигает 0 — статус подписки переключается на EXPIRED.
    """
    own = False
    if db is None:
        db = get_db_session()
        own = True

    try:
        cab: Optional[Cabinet] = (
            db.query(Cabinet).filter(Cabinet.spreadsheet_key == spreadsheet_key).first()
        )
        if not cab:
            return IncResult(False, None, False, None, None, "cabinet_not_found")

        user: Optional[User] = db.query(User).filter(User.id == cab.user_id).first()
        if not user:
            return IncResult(False, None, False, None, None, "user_not_found")

        sub = _pick_active_subscription(db, cab.user_id, cab)
        if not sub:
            return IncResult(
                False,
                None,
                False,
                user.telegram_user_id,
                user.full_name,
                "no_active_subscription",
            )

        # Блокируем подписку от гонок
        sub_locked: Optional[Subscription] = (
            db.query(Subscription)
            .filter(Subscription.id == sub.id)
            .with_for_update(skip_locked=True)
            .one_or_none()
        )
        if not sub_locked:
            return IncResult(
                False,
                None,
                False,
                user.telegram_user_id,
                user.full_name,
                "lock_conflict",
            )

        # Инкремент
        sub_locked.used_responses = (sub_locked.used_responses or 0) + 1

        # Остаток
        free_limit = sub_locked.free_responses_limit or 0
        remaining_after = max(0, free_limit - sub_locked.used_responses)

        # Если лимит исчерпан — EXPIRED
        if remaining_after <= 0:
            sub_locked.status = SubscriptionStatus.EXPIRED

        db.commit()

        threshold_hit = remaining_after == 0
        return IncResult(
            True,
            remaining_after,
            threshold_hit,
            user.telegram_user_id,
            user.full_name,
            None,
        )

    except Exception as e:
        if own:
            db.rollback()
        logger.exception("increment_used_response_by_spreadsheet failed")
        return IncResult(False, None, False, None, None, f"error:{e}")
    finally:
        if own:
            try:
                db.close()
            except Exception:
                pass
