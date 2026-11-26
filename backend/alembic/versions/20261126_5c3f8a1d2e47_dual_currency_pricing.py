"""dual currency pricing: pricing_rates, order pricing snapshot, paystack order payments

Revision ID: 5c3f8a1d2e47
Revises: 12d1bd9c86ec
Create Date: 2026-11-26
"""
import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '5c3f8a1d2e47'
down_revision: Union[str, Sequence[str], None] = '12d1bd9c86ec'
branch_labels = None
depends_on = None


def _initial_rate() -> str:
    try:
        from core.config import settings
        return settings.USD_KES_RATE
    except Exception:  # pragma: no cover
        return os.environ.get("USD_KES_RATE", "129.90")


def upgrade() -> None:
    op.create_table(
        'pricing_rates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('usd_kes_rate', sa.Numeric(12, 4), nullable=False),
        sa.Column('fee_percent', sa.Numeric(5, 2), nullable=False, server_default='0'),
        sa.Column('fee_fixed', sa.BigInteger(), nullable=False, server_default='0'),
        sa.Column('note', sa.String(255), nullable=True),
        sa.Column('source', sa.String(20), nullable=False, server_default='admin'),
        sa.Column('created_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('usd_kes_rate > 0', name='ck_pricing_rates_rate_positive'),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_pricing_rates_created_at', 'pricing_rates', ['created_at'])

    rate = _initial_rate()
    op.execute(sa.text("INSERT INTO pricing_rates (usd_kes_rate, fee_percent, fee_fixed, note, source) "
                       "VALUES (CAST(:r AS NUMERIC), 0, 0, 'Initial rate from USD_KES_RATE', 'config')").bindparams(r=rate))

    # Orders: add the pricing snapshot, backfilling existing (KES-priced) orders.
    for name, type_ in (('list_price', sa.BigInteger()), ('list_currency', sa.String(3)), ('price_usd', sa.BigInteger()),
                        ('price_kes', sa.BigInteger()), ('fee_amount', sa.BigInteger()), ('fx_rate', sa.Numeric(12, 4))):
        op.add_column('orders', sa.Column(name, type_, nullable=True))
    op.add_column('orders', sa.Column('pricing_rate_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_orders_pricing_rate_id', 'orders', 'pricing_rates', ['pricing_rate_id'], ['id'], ondelete='SET NULL')
    op.execute(sa.text(
        "UPDATE orders SET list_price = amount, list_currency = currency, price_kes = amount, fee_amount = 0, "
        "fx_rate = CAST(:r AS NUMERIC), price_usd = ROUND(amount / CAST(:r AS NUMERIC))").bindparams(r=rate))
    for name in ('list_price', 'list_currency', 'price_usd', 'price_kes', 'fee_amount', 'fx_rate'):
        op.alter_column('orders', name, nullable=False)
    op.alter_column('orders', 'fee_amount', server_default='0')

    # Transactions: link Paystack charges to orders and keep the rate used.
    op.add_column('transactions', sa.Column('order_id', sa.Integer(), nullable=True))
    op.add_column('transactions', sa.Column('fx_rate', sa.Numeric(12, 4), nullable=True))
    op.add_column('transactions', sa.Column('amount_usd', sa.BigInteger(), nullable=True))
    op.create_foreign_key('fk_transactions_order_id', 'transactions', 'orders', ['order_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_transactions_order_id', 'transactions', ['order_id'])


def downgrade() -> None:
    op.drop_index('ix_transactions_order_id', table_name='transactions')
    op.drop_constraint('fk_transactions_order_id', 'transactions', type_='foreignkey')
    for name in ('amount_usd', 'fx_rate', 'order_id'):
        op.drop_column('transactions', name)
    op.execute("UPDATE transactions SET purpose = 'wallet_deposit' WHERE purpose = 'order_payment'")
    op.drop_constraint('fk_orders_pricing_rate_id', 'orders', type_='foreignkey')
    for name in ('pricing_rate_id', 'fx_rate', 'fee_amount', 'price_kes', 'price_usd', 'list_currency', 'list_price'):
        op.drop_column('orders', name)
    op.drop_index('ix_pricing_rates_created_at', table_name='pricing_rates')
    op.drop_table('pricing_rates')
