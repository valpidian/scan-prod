"""add source audits and category target pages

Etapa E2: auditul de sursă și paginile-țintă. Aditivă: creează doar tabele noi.

Revision ID: 8d3f61a2b7c4
Revises: 5b2e8d41c9a7
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "8d3f61a2b7c4"
down_revision = "5b2e8d41c9a7"
branch_labels = None
depends_on = None


def _create_source_audits():
    op.create_table(
        "source_audits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("competitor_id", sa.Integer(), sa.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("brand_ok", sa.Boolean(), nullable=False),
        sa.Column("product_pages_ok", sa.Boolean(), nullable=False),
        sa.Column("structured_data", sa.String(length=255), nullable=True),
        sa.Column("robots_respected", sa.Boolean(), nullable=False),
        sa.Column("delay_seconds", sa.Float(), nullable=True),
        sa.Column("max_requests_per_run", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("audited_by", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_source_audits_competitor_id", "source_audits", ["competitor_id"])
    op.create_index("ix_source_audits_status", "source_audits", ["status"])
    op.create_index("ix_source_audits_created_at", "source_audits", ["created_at"])


def _create_category_target_pages():
    op.create_table(
        "category_target_pages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category_id", sa.Integer(), sa.ForeignKey("own_categories.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("competitor_id", sa.Integer(), sa.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=True),
        sa.Column("last_discovered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("category_id", "competitor_id", "url", name="uq_category_target_page"),
    )
    op.create_index("ix_category_target_pages_category_id", "category_target_pages", ["category_id"])
    op.create_index("ix_category_target_pages_competitor_id", "category_target_pages", ["competitor_id"])


def upgrade():
    # Ca la 5b2e8d41c9a7: baseline-ul poate crea deja tabelele pe o bază nouă.
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "source_audits" not in existing:
        _create_source_audits()
    if "category_target_pages" not in existing:
        _create_category_target_pages()


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("category_target_pages", "source_audits"):
        if table in existing:
            op.drop_table(table)
