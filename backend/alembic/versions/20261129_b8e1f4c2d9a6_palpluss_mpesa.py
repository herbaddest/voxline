"""Payments move from Paystack to M-Pesa through Palpluss

Revision ID: b8e1f4c2d9a6
Revises: a7d2c4e91f30
Create Date: 2026-11-29

* transactions: M-Pesa details (phone, provider status/IDs, result code, receipt, amount actually paid,
  livemode, last status check) and unique indexes so one provider transaction / one M-Pesa receipt can
  never be applied twice.
* New gateway default "palpluss". Old Paystack rows stay as history.
* Paystack attempts still "pending" can no longer be checked (the integration is removed), so they are
  marked abandoned. A customer who really paid one is handled by an admin wallet adjustment.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b8e1f4c2d9a6'
down_revision: Union[str, None] = 'a7d2c4e91f30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = [
    sa.Column('phone', sa.String(length=16), nullable=True),
    sa.Column('provider_status', sa.String(length=16), nullable=True),
    sa.Column('provider_request_id', sa.String(length=64), nullable=True),
    sa.Column('provider_checkout_id', sa.String(length=64), nullable=True),
    sa.Column('result_code', sa.String(length=16), nullable=True),
    sa.Column('mpesa_receipt', sa.String(length=32), nullable=True),
    sa.Column('amount_paid', sa.BigInteger(), nullable=True),
    sa.Column('livemode', sa.Boolean(), nullable=True),
    sa.Column('last_checked_at', sa.DateTime(timezone=True), nullable=True),
]


def upgrade() -> None:
    for col in COLUMNS:
        op.add_column('transactions', col)
    op.create_index('uq_transactions_gateway_txid', 'transactions', ['gateway', 'gateway_transaction_id'], unique=True)
    op.create_index('uq_transactions_mpesa_receipt', 'transactions', ['mpesa_receipt'], unique=True)
    op.execute(
        "UPDATE transactions SET status = 'abandoned', "
        "gateway_response = 'Paystack checkout not completed (payment provider changed to M-Pesa)' "
        "WHERE gateway = 'paystack' AND status = 'pending'"
    )


def downgrade() -> None:
    # 'cancelled' is new in this revision (status is VARCHAR(32) with no CHECK constraint — native_enum=False and
    # SQLAlchemy 2 does not create one — so the upgrade needs no DDL for it). Older code cannot read the value.
    op.execute("UPDATE transactions SET status = 'failed' WHERE status = 'cancelled'")
    op.drop_index('uq_transactions_mpesa_receipt', table_name='transactions')
    op.drop_index('uq_transactions_gateway_txid', table_name='transactions')
    for col in reversed(COLUMNS):
        op.drop_column('transactions', col.name)
