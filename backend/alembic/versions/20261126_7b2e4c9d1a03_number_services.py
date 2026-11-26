"""number services (activation / rental, SMS / voice delivery), proxy IP version

Revision ID: 7b2e4c9d1a03
Revises: 5c3f8a1d2e47
Create Date: 2026-11-26

* number_services + number_service_prices (default row per service with country_id NULL, optional
  per-country overrides; partial unique indexes keep one of each).
* orders: number_service_id, number_mode, delivery_method, activated_at, activation_expires_at.
* phone_numbers: price / currency become optional (numbers are now priced per service).
* proxy_products / proxy_orders: ip_version (existing rows are IPv4).

Existing number orders keep working: their new columns stay NULL and they are treated as rentals.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '7b2e4c9d1a03'
down_revision: Union[str, Sequence[str], None] = '5c3f8a1d2e47'
branch_labels = None
depends_on = None


def _enum(*values, name):
    return sa.Enum(*values, name=name, native_enum=False, length=32)


def upgrade() -> None:
    op.create_table(
        'number_services',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('slug', sa.String(40), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('is_general', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('description', sa.String(255), nullable=True),
        sa.Column('match_keywords', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('sort_order', sa.Integer(), nullable=False, server_default='100'),
        sa.Column('is_seeded', sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('slug'),
    )
    op.create_table(
        'number_service_prices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('service_id', sa.Integer(), nullable=False),
        sa.Column('country_id', sa.Integer(), nullable=True),
        sa.Column('currency', sa.String(3), nullable=False, server_default='USD'),
        sa.Column('activation_price', sa.Integer(), nullable=True),
        sa.Column('rental_7d_price', sa.Integer(), nullable=True),
        sa.Column('rental_30d_price', sa.Integer(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['service_id'], ['number_services.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['country_id'], ['countries.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_number_service_prices_service_id', 'number_service_prices', ['service_id'])
    op.create_index('ix_number_service_prices_country_id', 'number_service_prices', ['country_id'])
    op.create_index('uq_nsp_service_default', 'number_service_prices', ['service_id'], unique=True,
                    postgresql_where=sa.text('country_id IS NULL'))
    op.create_index('uq_nsp_service_country', 'number_service_prices', ['service_id', 'country_id'], unique=True,
                    postgresql_where=sa.text('country_id IS NOT NULL'))

    op.add_column('orders', sa.Column('number_service_id', sa.Integer(), nullable=True))
    op.add_column('orders', sa.Column('number_mode', _enum('activation', 'rental', name='number_mode'), nullable=True))
    op.add_column('orders', sa.Column('delivery_method', _enum('sms', 'voice', name='delivery_method'), nullable=True))
    op.add_column('orders', sa.Column('activated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('activation_expires_at', sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key('fk_orders_number_service_id', 'orders', 'number_services', ['number_service_id'], ['id'],
                          ondelete='SET NULL')
    op.create_index('ix_orders_number_service_id', 'orders', ['number_service_id'])
    op.create_index('ix_orders_activation_expires_at', 'orders', ['activation_expires_at'])

    op.alter_column('phone_numbers', 'price', existing_type=sa.Integer(), nullable=True)
    op.alter_column('phone_numbers', 'currency', existing_type=sa.String(3), nullable=True)

    op.add_column('proxy_products', sa.Column('ip_version', _enum('ipv4', 'ipv6', name='proxy_ip_version'),
                                              nullable=False, server_default='ipv4'))
    op.add_column('proxy_orders', sa.Column('ip_version', _enum('ipv4', 'ipv6', name='proxy_order_ip_version'),
                                            nullable=False, server_default='ipv4'))


def downgrade() -> None:
    op.drop_column('proxy_orders', 'ip_version')
    op.drop_column('proxy_products', 'ip_version')
    # Lines added after this revision may have no price; give them 0 so the NOT NULL can come back.
    op.execute("UPDATE phone_numbers SET price = 0 WHERE price IS NULL")
    op.execute("UPDATE phone_numbers SET currency = 'KES' WHERE currency IS NULL")
    op.alter_column('phone_numbers', 'currency', existing_type=sa.String(3), nullable=False)
    op.alter_column('phone_numbers', 'price', existing_type=sa.Integer(), nullable=False)
    op.drop_index('ix_orders_activation_expires_at', table_name='orders')
    op.drop_index('ix_orders_number_service_id', table_name='orders')
    op.drop_constraint('fk_orders_number_service_id', 'orders', type_='foreignkey')
    for name in ('activation_expires_at', 'activated_at', 'delivery_method', 'number_mode', 'number_service_id'):
        op.drop_column('orders', name)
    op.drop_index('uq_nsp_service_country', table_name='number_service_prices')
    op.drop_index('uq_nsp_service_default', table_name='number_service_prices')
    op.drop_index('ix_number_service_prices_country_id', table_name='number_service_prices')
    op.drop_index('ix_number_service_prices_service_id', table_name='number_service_prices')
    op.drop_table('number_service_prices')
    op.drop_table('number_services')
