"""credit packs: $5 minimum in $5 steps

Revision ID: e3b9a7d41c62
Revises: c4d81f2a9e55
Create Date: 2026-11-27

* The packs on sale become $5, $10, $15, $20, $25 ("Most popular") and $50. Missing ones are added,
  and existing ones are reordered.
* Any pack under $5 or not a multiple of $5 is hidden. It is not deleted, because past top-ups may
  reference it.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'e3b9a7d41c62'
down_revision: Union[str, None] = 'c4d81f2a9e55'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# credits (USD cents) -> sort order
PACKS = {500: 10, 1000: 20, 1500: 30, 2000: 40, 2500: 50, 5000: 60}
ADDED = (1500, 2000)


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE credit_packs SET is_active = false, updated_at = now() "
                         "WHERE credits < 500 OR credits % 500 <> 0"))
    for credits, order in PACKS.items():
        found = conn.execute(sa.text("SELECT id FROM credit_packs WHERE credits = :c ORDER BY id LIMIT 1"), {"c": credits}).scalar()
        if found is None:
            conn.execute(sa.text("INSERT INTO credit_packs (credits, label, is_active, sort_order, created_at, updated_at) "
                                 "VALUES (:c, NULL, true, :o, now(), now())"), {"c": credits, "o": order})
        else:
            conn.execute(sa.text("UPDATE credit_packs SET sort_order = :o, updated_at = now() WHERE id = :i"), {"o": order, "i": found})


def downgrade() -> None:
    conn = op.get_bind()
    for credits in ADDED:
        # Remove the packs this migration added, unless someone has bought one (then just hide it).
        conn.execute(sa.text("DELETE FROM credit_packs p WHERE p.credits = :c AND NOT EXISTS "
                             "(SELECT 1 FROM transactions t WHERE t.credit_pack_id = p.id)"), {"c": credits})
        conn.execute(sa.text("UPDATE credit_packs SET is_active = false WHERE credits = :c"), {"c": credits})
    for credits, order in {500: 10, 1000: 20, 2500: 30, 5000: 40}.items():
        conn.execute(sa.text("UPDATE credit_packs SET sort_order = :o WHERE credits = :c"), {"o": order, "c": credits})
