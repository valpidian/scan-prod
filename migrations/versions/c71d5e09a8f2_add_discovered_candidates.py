"""add discovered candidates

Etapele E4–E5: candidații consolidați din apariții și deciziile de revizuire.
Aditivă: creează doar tabele noi.

Revision ID: c71d5e09a8f2
Revises: a4c9e2f17b30
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "c71d5e09a8f2"
down_revision = "a4c9e2f17b30"
branch_labels = None
depends_on = None


def _create_discovered_candidates():
    op.create_table(
        "discovered_candidates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brand_id", sa.Integer(), sa.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key_type", sa.String(length=10), nullable=False),
        sa.Column("key_value", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("model_code", sa.String(length=80), nullable=True),
        sa.Column("mpn", sa.String(length=80), nullable=True),
        sa.Column("gtin", sa.String(length=32), nullable=True),
        sa.Column("usage", sa.Integer(), nullable=False),
        sa.Column("sites_in_category", sa.Integer(), nullable=False),
        sa.Column("price_min", sa.Float(), nullable=True),
        sa.Column("price_median", sa.Float(), nullable=True),
        sa.Column("price_max", sa.Float(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(), nullable=True),
        sa.Column("auto_status", sa.String(length=20), nullable=False),
        sa.Column("own_product_id", sa.Integer(), sa.ForeignKey("competitor_products.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("own_match_score", sa.Float(), nullable=True),
        sa.Column("own_match_reason", sa.String(length=120), nullable=True),
        sa.Column("decision", sa.String(length=20), nullable=True),
        sa.Column("decision_note", sa.String(length=255), nullable=True),
        sa.Column("decided_by", sa.String(length=80), nullable=True),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("category_id", "brand_id", "key_type", "key_value", name="uq_candidate_key"),
    )
    for column in ("category_id", "brand_id", "usage", "auto_status", "decision"):
        op.create_index(f"ix_discovered_candidates_{column}", "discovered_candidates", [column])


def _create_candidate_sightings():
    op.create_table(
        "candidate_sightings",
        sa.Column("candidate_id", sa.Integer(), sa.ForeignKey("discovered_candidates.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("sighting_id", sa.Integer(), sa.ForeignKey("discovery_sightings.id", ondelete="CASCADE"),
                  primary_key=True, unique=True),
    )


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "discovered_candidates" not in existing:
        _create_discovered_candidates()
    if "candidate_sightings" not in existing:
        _create_candidate_sightings()


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("candidate_sightings", "discovered_candidates"):
        if table in existing:
            op.drop_table(table)
