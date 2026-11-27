"""retire African countries from the catalogue

Revision ID: f6a2c8e01b37
Revises: e3b9a7d41c62
Create Date: 2026-11-27

* Switches off Kenya, Nigeria, Ghana, South Africa, Uganda, Tanzania and Rwanda. Inactive countries are
  hidden from numbers, proxies and RDPs. The rows stay, so past orders and services keep their country.
* Seeded proxy products and RDP plans in those countries become `inactive` so they also drop out of the
  admin's "active" lists. Listings an admin created are left alone (the inactive country already hides
  them from customers).
* An admin can switch a country back on in Admin → Countries. This migration only runs once.

UK, China and Australia inventory is added by `python -m scripts.seed`.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'f6a2c8e01b37'
down_revision: Union[str, None] = 'e3b9a7d41c62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RETIRED = ('KE', 'NG', 'GH', 'ZA', 'UG', 'TZ', 'RW')
_in = sa.bindparam('isos', expanding=True)


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE countries SET is_active = false WHERE iso_code IN :isos").bindparams(_in), {"isos": list(RETIRED)})
    for table in ('proxy_products', 'rdp_plans'):
        conn.execute(sa.text(
            f"UPDATE {table} SET status = 'inactive', updated_at = now() "
            f"WHERE is_seeded AND status = 'active' AND country_id IN (SELECT id FROM countries WHERE iso_code IN :isos)"
        ).bindparams(_in), {"isos": list(RETIRED)})


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE countries SET is_active = true WHERE iso_code IN :isos").bindparams(_in), {"isos": list(RETIRED)})
    for table in ('proxy_products', 'rdp_plans'):
        conn.execute(sa.text(
            f"UPDATE {table} SET status = 'active' "
            f"WHERE is_seeded AND status = 'inactive' AND country_id IN (SELECT id FROM countries WHERE iso_code IN :isos)"
        ).bindparams(_in), {"isos": list(RETIRED)})
