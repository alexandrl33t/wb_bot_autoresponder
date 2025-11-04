"""move_sub

Revision ID: d9b680e85bee
Revises: db491432abed
Create Date: 2025-11-04 21:25:07.856612

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import Table, Column, String, Integer, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID as PG_UUID, TIMESTAMP
from sqlalchemy.orm import Session
from enum import Enum


# revision identifiers, used by Alembic.
revision: str = "d9b680e85bee"
down_revision: Union[str, Sequence[str], None] = "db491432abed"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    session = Session(bind=bind)

    # Опишем «минимальные» таблицы для выборки/апдейта
    subscriptions = sa.Table(
        "subscriptions",
        sa.MetaData(),
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("free_responses_limit", sa.Integer, nullable=False),
        sa.Column("used_responses", sa.Integer, nullable=False),
        sa.Column("created_at", TIMESTAMP(timezone=True)),
        # СТАРОЕ поле — ещё существует на момент этой миграции
        sa.Column("cabinet_id", PG_UUID(as_uuid=True)),
    )

    cabinets = sa.Table(
        "cabinets",
        sa.MetaData(),
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", PG_UUID(as_uuid=True), nullable=False),
        sa.Column(
            "sub_id", PG_UUID(as_uuid=True)
        ),  # НОВОЕ поле (уже добавлено миграцией №1)
    )

    try:
        # найдём все связки cabinet_id -> список подписок
        rows = session.execute(
            sa.select(
                subscriptions.c.id,
                subscriptions.c.cabinet_id,
                subscriptions.c.status,
                subscriptions.c.created_at,
            ).where(subscriptions.c.cabinet_id.isnot(None))
        ).all()

        # группируем по cabinet_id
        from collections import defaultdict

        bucket = defaultdict(list)
        for r in rows:
            bucket[r.cabinet_id].append(r)

        # для каждого кабинета выбираем «лучшую» подписку:
        # 1) последняя с status='active'
        # 2) иначе просто самая поздняя по created_at
        for cab_id, subs in bucket.items():
            chosen = None

            # сортируем по created_at (None -> раньше)
            subs_sorted = sorted(
                subs, key=lambda x: (x.created_at or sa.sql.null()), reverse=True
            )

            # ищем активную
            for s in subs_sorted:
                if (s.status or "").lower() == "active":
                    chosen = s
                    break

            if chosen is None and subs_sorted:
                chosen = subs_sorted[0]

            if chosen is None:
                continue

            # установим cabinets.sub_id = chosen.id (если ещё пусто/перезаписываем)
            session.execute(
                sa.update(cabinets)
                .where(cabinets.c.id == cab_id)
                .values(sub_id=chosen.id)
            )

        session.commit()

    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    session = Session(bind=bind)

    subscriptions = sa.Table(
        "subscriptions",
        sa.MetaData(),
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True),
        sa.Column("cabinet_id", PG_UUID(as_uuid=True)),
    )

    cabinets = sa.Table(
        "cabinets",
        sa.MetaData(),
        sa.Column("id", PG_UUID(as_uuid=True), primary_key=True),
        sa.Column("sub_id", PG_UUID(as_uuid=True)),
    )

    try:
        # кабы с sub_id -> вернуть связь в subscriptions.cabinet_id
        rows = session.execute(
            sa.select(cabinets.c.id, cabinets.c.sub_id).where(
                cabinets.c.sub_id.isnot(None)
            )
        ).all()

        for r in rows:
            # поставим cabinet_id только если пусто, чтобы минимально вмешиваться
            session.execute(
                sa.update(subscriptions)
                .where(subscriptions.c.id == r.sub_id)
                .values(cabinet_id=r.id)
            )

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
