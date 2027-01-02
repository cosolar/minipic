"""site brand, smtp and email verification codes

Revision ID: 9f2b6c4d8e11
Revises: 7c1d9e4a2b10
Create Date: 2026-12-29 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '9f2b6c4d8e11'
down_revision: Union[str, None] = '7c1d9e4a2b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        batch_op.add_column(sa.Column('site_name', sa.String(length=64), nullable=False, server_default='MiniPic'))
        batch_op.add_column(sa.Column('site_subtitle', sa.String(length=64), nullable=False, server_default='MINIPIC'))
        batch_op.add_column(sa.Column('site_logo', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('smtp_enabled', sa.SmallInteger(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('smtp_host', sa.String(length=255), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('smtp_port', sa.Integer(), nullable=False, server_default='465'))
        batch_op.add_column(sa.Column('smtp_username', sa.String(length=255), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('smtp_password', sa.String(length=255), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('smtp_encryption', sa.String(length=16), nullable=False, server_default='ssl'))
        batch_op.add_column(sa.Column('smtp_from_email', sa.String(length=255), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('smtp_from_name', sa.String(length=128), nullable=False, server_default=''))

    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('email', sa.String(length=255), nullable=True))
        batch_op.create_index(batch_op.f('ix_users_email'), ['email'], unique=False)

    op.create_table(
        'email_verification_codes',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('code_hash', sa.String(length=64), nullable=False),
        sa.Column('purpose', sa.String(length=32), nullable=False, server_default='register'),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used', sa.SmallInteger(), nullable=False, server_default='0'),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('email_verification_codes', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_email_verification_codes_email'), ['email'], unique=False)
        batch_op.create_index(batch_op.f('ix_email_verification_codes_purpose'), ['purpose'], unique=False)
        batch_op.create_index(batch_op.f('ix_email_verification_codes_created_at'), ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_table('email_verification_codes')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_email'))
        batch_op.drop_column('email')
    with op.batch_alter_table('site_settings', schema=None) as batch_op:
        for col in (
            'smtp_from_name', 'smtp_from_email', 'smtp_encryption', 'smtp_password',
            'smtp_username', 'smtp_port', 'smtp_host', 'smtp_enabled',
            'site_logo', 'site_subtitle', 'site_name',
        ):
            batch_op.drop_column(col)
