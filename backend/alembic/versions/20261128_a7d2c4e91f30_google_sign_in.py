"""Sign in with Google

Revision ID: a7d2c4e91f30
Revises: f6a2c8e01b37
Create Date: 2026-11-28

* users.google_sub: the Google account ID, unique, set on the first Google sign-in.
* users.has_password: false for accounts created through Google (they can set a password later in Account).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a7d2c4e91f30'
down_revision: Union[str, None] = 'f6a2c8e01b37'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('users', sa.Column('has_password', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column('users', sa.Column('google_sub', sa.String(length=64), nullable=True))
    op.create_unique_constraint('uq_users_google_sub', 'users', ['google_sub'])


def downgrade() -> None:
    op.drop_constraint('uq_users_google_sub', 'users', type_='unique')
    op.drop_column('users', 'google_sub')
    op.drop_column('users', 'has_password')
