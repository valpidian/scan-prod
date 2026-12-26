"""add product image url and image selector

Adaugă adresa imaginii produsului (`competitor_products.image_url`) și selectorul opțional al imaginii
(`scraping_configs.sel_imagine`). Aditivă: coloane nule, fără modificarea datelor existente.

Revision ID: a7c3e91d5b28
Revises: f5b8c2d6e413
Create Date: 2026-12-25

"""
from alembic import op
import sqlalchemy as sa


revision = "a7c3e91d5b28"
down_revision = "f5b8c2d6e413"
branch_labels = None
depends_on = None


def _columns(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    if "image_url" not in _columns("competitor_products"):
        with op.batch_alter_table("competitor_products") as batch:
            batch.add_column(sa.Column("image_url", sa.Text(), nullable=True))
    if "sel_imagine" not in _columns("scraping_configs"):
        with op.batch_alter_table("scraping_configs") as batch:
            batch.add_column(sa.Column("sel_imagine", sa.String(length=512), nullable=True))


def downgrade():
    if "sel_imagine" in _columns("scraping_configs"):
        with op.batch_alter_table("scraping_configs") as batch:
            batch.drop_column("sel_imagine")
    if "image_url" in _columns("competitor_products"):
        with op.batch_alter_table("competitor_products") as batch:
            batch.drop_column("image_url")
