"""drop custom_domains

Revision ID: 7c1d9e4a2b10
Revises: cf5757cef76d
Create Date: 2026-12-29 13:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '7c1d9e4a2b10'
down_revision: Union[str, None] = 'cf5757cef76d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table('custom_domains')


def downgrade() -> None:
    op.create_table(
        'custom_domains',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('owner_id', sa.BigInteger(), nullable=True),
        sa.Column('domain', sa.String(length=255), nullable=False),
        sa.Column('bucket', sa.String(length=64), nullable=True),
        sa.Column('label', sa.String(length=128), nullable=True),
        sa.Column('is_default', sa.SmallInteger(), nullable=False),
        sa.Column('enabled', sa.SmallInteger(), nullable=False),
        sa.Column('verified', sa.SmallInteger(), nullable=False),
        sa.Column('last_checked_at', sa.DateTime(), nullable=True),
        sa.Column('check_message', sa.String(length=512), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('custom_domains', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_custom_domains_owner_id'), ['owner_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_custom_domains_bucket'), ['bucket'], unique=False)
        batch_op.create_index(batch_op.f('ix_custom_domains_domain'), ['domain'], unique=True)
        batch_op.create_index(batch_op.f('ix_custom_domains_is_default'), ['is_default'], unique=False)
