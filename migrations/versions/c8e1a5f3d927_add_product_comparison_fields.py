"""add product comparison fields

DP1/DP2: câmpuri de produs pentru comparare (monedă, preț vechi, unitate, disponibilitate, GTIN, MPN, specificații)
și selectorii opționali ai sursei pentru unitate, stoc, preț vechi și specificații.
Aditivă și idempotentă: coloane nule, fără modificarea datelor existente.

Revision ID: c8e1a5f3d927
Revises: b9d4f2a6c183
Create Date: 2026-12-26

"""
from alembic import op
import sqlalchemy as sa


revision = "c8e1a5f3d927"
down_revision = "b9d4f2a6c183"
branch_labels = None
depends_on = None

PRODUCT_COLUMNS = (
    ("moneda", sa.String(length=8)),
    ("pret_vechi", sa.Float()),
    ("unitate", sa.String(length=30)),
    ("disponibilitate", sa.String(length=20)),
    ("gtin", sa.String(length=32)),
    ("mpn", sa.String(length=80)),
    ("specificatii", sa.Text()),
)
CONFIG_COLUMNS = ("sel_unitate", "sel_stoc", "sel_pret_vechi", "sel_specificatii")
GTIN_INDEX = "ix_competitor_products_gtin"


def _columns(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table):
    return {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade():
    have = _columns("competitor_products")
    with op.batch_alter_table("competitor_products") as batch:
        for name, kind in PRODUCT_COLUMNS:
            if name not in have:
                batch.add_column(sa.Column(name, kind, nullable=True))
    if GTIN_INDEX not in _indexes("competitor_products"):
        op.create_index(GTIN_INDEX, "competitor_products", ["gtin"])
    have = _columns("scraping_configs")
    with op.batch_alter_table("scraping_configs") as batch:
        for name in CONFIG_COLUMNS:
            if name not in have:
                batch.add_column(sa.Column(name, sa.String(length=512), nullable=True))


def downgrade():
    if GTIN_INDEX in _indexes("competitor_products"):
        op.drop_index(GTIN_INDEX, table_name="competitor_products")
    have = _columns("scraping_configs")
    with op.batch_alter_table("scraping_configs") as batch:
        for name in CONFIG_COLUMNS:
            if name in have:
                batch.drop_column(name)
    have = _columns("competitor_products")
    with op.batch_alter_table("competitor_products") as batch:
        for name, _ in PRODUCT_COLUMNS:
            if name in have:
                batch.drop_column(name)
