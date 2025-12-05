"""only_for_comments_update_existing

Revision ID: 7621255c04d8
Revises: c315fce41357
Create Date: 2025-12-05 15:12:27.028920

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7621255c04d8"
down_revision: Union[str, Sequence[str], None] = "c315fce41357"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Обновляем все существующие записи
    op.execute(sa.text("UPDATE cabinets SET only_for_comments = FALSE"))


def downgrade() -> None:
    # В откате по логике можно вернуть True,
    # но чаще всего делается простое обнуление
    op.execute(sa.text("UPDATE cabinets SET only_for_comments = TRUE"))
