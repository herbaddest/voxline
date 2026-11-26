"""credits: USD credit balance bought in packs

Revision ID: c4d81f2a9e55
Revises: 7b2e4c9d1a03
Create Date: 2026-11-26

* credit_packs (1 credit = $1, amounts in USD cents), seeded with $5 / $10 / $25 / $50. Admins can edit,
  hide or add packs in Admin → Pricing.
* transactions: fee_amount (KES fee included in the charge) and credit_pack_id.
* wallets move from KES to USD credits. Each non-zero KES balance is converted once at the current
  admin rate and the conversion is recorded in the ledger as two adjustment entries (a KES debit to 0
  and a USD credit), so the history stays auditable. Older ledger rows keep their KES currency.
"""
from decimal import ROUND_HALF_UP, Decimal
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'c4d81f2a9e55'
down_revision: Union[str, Sequence[str], None] = '7b2e4c9d1a03'
branch_labels = None
depends_on = None

DEFAULT_PACKS = [(500, None, 10), (1000, None, 20), (2500, "Most popular", 30), (5000, None, 40)]


def _rate(conn) -> Decimal:
    r = conn.execute(sa.text("SELECT usd_kes_rate FROM pricing_rates ORDER BY created_at DESC, id DESC LIMIT 1")).scalar()
    return Decimal(str(r)) if r else Decimal("129.90")


def _round(v: Decimal) -> int:
    return int(v.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def upgrade() -> None:
    op.create_table(
        'credit_packs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('credits', sa.BigInteger(), nullable=False),
        sa.Column('label', sa.String(length=60), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('credits > 0', name='ck_credit_packs_credits_positive'),
        sa.PrimaryKeyConstraint('id'),
    )
    packs = sa.table('credit_packs', sa.column('credits', sa.BigInteger), sa.column('label', sa.String),
                     sa.column('sort_order', sa.Integer))
    op.bulk_insert(packs, [{"credits": c, "label": l, "sort_order": s} for c, l, s in DEFAULT_PACKS])

    op.add_column('transactions', sa.Column('fee_amount', sa.BigInteger(), nullable=False, server_default='0'))
    op.add_column('transactions', sa.Column('credit_pack_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_transactions_credit_pack_id', 'transactions', 'credit_packs', ['credit_pack_id'], ['id'],
                          ondelete='SET NULL')

    conn = op.get_bind()
    rate = _rate(conn)
    wallets = conn.execute(sa.text("SELECT id, balance FROM wallets WHERE currency <> 'USD'")).all()
    for wallet_id, balance in wallets:
        if balance > 0:
            usd = _round(Decimal(balance) / rate)
            note = f"KES {balance / 100:,.2f} converted to ${usd / 100:,.2f} in credits at 1 USD = KES {rate:.2f}"
            conn.execute(sa.text(
                "INSERT INTO wallet_transactions (wallet_id, entry_type, kind, amount, balance_after, currency, reference, description) "
                "VALUES (:w, 'debit', 'adjustment', :a, 0, 'KES', :r, :d)"),
                {"w": wallet_id, "a": balance, "r": f"CNV-KES-{wallet_id}", "d": f"Balance moved to credits: {note}"})
            if usd > 0:
                conn.execute(sa.text(
                    "INSERT INTO wallet_transactions (wallet_id, entry_type, kind, amount, balance_after, currency, reference, description) "
                    "VALUES (:w, 'credit', 'adjustment', :a, :a, 'USD', :r, :d)"),
                    {"w": wallet_id, "a": usd, "r": f"CNV-USD-{wallet_id}", "d": f"Credits from previous balance: {note}"})
            conn.execute(sa.text("UPDATE wallets SET balance = :b, currency = 'USD' WHERE id = :w"), {"b": usd, "w": wallet_id})
        else:
            conn.execute(sa.text("UPDATE wallets SET currency = 'USD' WHERE id = :w"), {"w": wallet_id})


def downgrade() -> None:
    conn = op.get_bind()
    rate = _rate(conn)
    for wallet_id, balance in conn.execute(sa.text("SELECT id, balance FROM wallets WHERE currency = 'USD'")).all():
        kes = _round(Decimal(balance) * rate)
        conn.execute(sa.text("UPDATE wallets SET balance = :b, currency = 'KES' WHERE id = :w"), {"b": kes, "w": wallet_id})
    conn.execute(sa.text("DELETE FROM wallet_transactions WHERE reference LIKE 'CNV-%'"))
    op.drop_constraint('fk_transactions_credit_pack_id', 'transactions', type_='foreignkey')
    op.drop_column('transactions', 'credit_pack_id')
    op.drop_column('transactions', 'fee_amount')
    op.drop_table('credit_packs')
