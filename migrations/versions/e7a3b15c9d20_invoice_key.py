"""invoice key

Revision ID: e7a3b15c9d20
Revises: c41d7a92e5b3
Create Date: 2026-11-19 10:20:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'e7a3b15c9d20'
down_revision = 'c41d7a92e5b3'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('sales_orders', sa.Column('invoice_key', sa.String(length=255), nullable=True))


def downgrade():
    op.drop_column('sales_orders', 'invoice_key')