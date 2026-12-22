"""add discovery runs and sightings

Etapa E3: rulările de descoperire și aparițiile pe paginile-țintă. Aditivă: creează doar tabele noi.

Revision ID: a4c9e2f17b30
Revises: 8d3f61a2b7c4
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "a4c9e2f17b30"
down_revision = "8d3f61a2b7c4"
branch_labels = None
depends_on = None


def _create_discovery_runs():
    op.create_table(
        "discovery_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("started_by", sa.String(length=80), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        *[sa.Column(name, sa.Integer(), nullable=False) for name in (
            "pages_total", "pages_done", "urls_found", "products_scraped", "sightings_kept",
            "skipped_brand", "skipped_matrix", "skipped_robots", "errors",
        )],
        sa.Column("error_summary", sa.Text(), nullable=True),
    )
    op.create_index("ix_discovery_runs_status", "discovery_runs", ["status"])
    op.create_index("ix_discovery_runs_started_at", "discovery_runs", ["started_at"])


def _create_discovery_sightings():
    op.create_table(
        "discovery_sightings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("discovery_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("target_page_id", sa.Integer(), sa.ForeignKey("category_target_pages.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("competitor_products.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("competitor_id", sa.Integer(), sa.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brand_id", sa.Integer(), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("model_code", sa.String(length=80), nullable=True),
        sa.Column("mpn", sa.String(length=80), nullable=True),
        sa.Column("gtin", sa.String(length=32), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("product_id", "category_id", name="uq_sighting_product_category"),
    )
    for column in ("run_id", "target_page_id", "product_id", "competitor_id", "category_id", "brand_id",
                   "model_code", "gtin", "last_seen_at"):
        op.create_index(f"ix_discovery_sightings_{column}", "discovery_sightings", [column])


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "discovery_runs" not in existing:
        _create_discovery_runs()
    if "discovery_sightings" not in existing:
        _create_discovery_sightings()


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("discovery_sightings", "discovery_runs"):
        if table in existing:
            op.drop_table(table)
