"""default_only_comm

Revision ID: f3aa31faff45
Revises: e20bf06c3041
Create Date: 2025-12-17 20:33:41.385560

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3aa31faff45'
down_revision: Union[str, Sequence[str], None] = 'e20bf06c3041'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
