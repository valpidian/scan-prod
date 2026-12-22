"""add brand dictionary and matrix

Etapa E1a: dicționarul de branduri, categoriile proprii și matricea brand–categorie.
Aditivă: creează doar tabele noi; nu modifică datele existente.

Revision ID: 5b2e8d41c9a7
Revises: c4be7a91f230
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "5b2e8d41c9a7"
down_revision = "c4be7a91f230"
branch_labels = None
depends_on = None

TABLES = ("brand_categories", "own_product_categories", "own_categories", "brand_aliases", "brands")


def _create_brands():
    op.create_table(
        "brands",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_brands_name", "brands", ["name"], unique=True)


def _create_brand_aliases():
    op.create_table(
        "brand_aliases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("alias", sa.String(length=120), nullable=False),
        sa.Column("brand_id", sa.Integer(), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_brand_aliases_alias", "brand_aliases", ["alias"], unique=True)
    op.create_index("ix_brand_aliases_brand_id", "brand_aliases", ["brand_id"])
    op.create_index("ix_brand_aliases_status", "brand_aliases", ["status"])


def _create_own_categories():
    op.create_table(
        "own_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=True),
        sa.Column("depth", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_own_categories_path", "own_categories", ["path"], unique=True)
    op.create_index("ix_own_categories_parent_id", "own_categories", ["parent_id"])


def _create_own_product_categories():
    op.create_table(
        "own_product_categories",
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("competitor_products.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("origin", sa.String(length=20), nullable=False),
    )
    op.create_index("ix_own_product_categories_category_id", "own_product_categories", ["category_id"])


def _create_brand_categories():
    op.create_table(
        "brand_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("brand_id", sa.Integer(), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("n_own", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("max_new_per_run", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("brand_id", "category_id", name="uq_brand_category"),
    )
    op.create_index("ix_brand_categories_brand_id", "brand_categories", ["brand_id"])
    op.create_index("ix_brand_categories_category_id", "brand_categories", ["category_id"])
    op.create_index("ix_brand_categories_status", "brand_categories", ["status"])


def upgrade():
    # Baseline-ul (72551dcbe025) creează schema din modelele curente, deci pe o bază nouă
    # tabelele pot exista deja: se creează doar cele lipsă.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table, create in (
        ("brands", _create_brands),
        ("brand_aliases", _create_brand_aliases),
        ("own_categories", _create_own_categories),
        ("own_product_categories", _create_own_product_categories),
        ("brand_categories", _create_brand_categories),
    ):
        if table not in existing:
            create()


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in TABLES:
        if table in existing:
            op.drop_table(table)
