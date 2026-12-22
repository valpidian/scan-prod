"""add site profiles and source platforms

Biblioteca de profiluri de site: platforma recunoscută pe fiecare sursă și profilurile de selectori salvate.
Aditivă: creează doar tabele noi.

Revision ID: f5b8c2d6e413
Revises: e3a7f0c4d915
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "f5b8c2d6e413"
down_revision = "e3a7f0c4d915"
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "source_platforms" not in existing:
        op.create_table(
            "source_platforms",
            sa.Column("competitor_code", sa.String(length=32), primary_key=True),
            sa.Column("platform", sa.String(length=40), nullable=True),
            sa.Column("confidence", sa.Float(), nullable=False),
            sa.Column("evidence", sa.Text(), nullable=True),
            sa.Column("structured", sa.Text(), nullable=True),
            sa.Column("sitemaps", sa.Text(), nullable=True),
            sa.Column("detected_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_source_platforms_platform", "source_platforms", ["platform"])
    if "site_profiles" not in existing:
        op.create_table(
            "site_profiles",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=80), nullable=False, unique=True),
            sa.Column("platform", sa.String(length=40), nullable=True),
            sa.Column("selectors", sa.Text(), nullable=False),
            sa.Column("url_filter", sa.String(length=512), nullable=True),
            sa.Column("notes", sa.String(length=255), nullable=True),
            sa.Column("source_code", sa.String(length=32), nullable=True),
            sa.Column("quality", sa.Text(), nullable=True),
            sa.Column("created_by", sa.String(length=80), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_site_profiles_platform", "site_profiles", ["platform"])


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("site_profiles", "source_platforms"):
        if table in existing:
            op.drop_table(table)
