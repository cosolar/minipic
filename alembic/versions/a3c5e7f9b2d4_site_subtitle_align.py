"""site subtitle align

Revision ID: a3c5e7f9b2d4
Revises: 9f2b6c4d8e11
Create Date: 2026-12-29 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3c5e7f9b2d4'
down_revision: Union[str, None] = '9f2b6c4d8e11'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('site_subtitle_align', sa.String(length=16), nullable=False, server_default='left')
        )


def downgrade() -> None:
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        batch_op.drop_column('site_subtitle_align')
