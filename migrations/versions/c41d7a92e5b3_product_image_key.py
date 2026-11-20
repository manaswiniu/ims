"""product image key

Revision ID: c41d7a92e5b3
Revises: 8b408f5f85f4
Create Date: 2026-11-18 14:05:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'c41d7a92e5b3'
down_revision = '8b408f5f85f4'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('products', sa.Column('image_key', sa.String(length=255), nullable=True))


def downgrade():
    op.drop_column('products', 'image_key')