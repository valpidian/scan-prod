"""add scraping job mode

Adaugă `scraping_jobs.mode` („full” = scanare completă, „images” = doar imaginile produselor deja scanate).
Aditivă: coloană cu valoare implicită, fără modificarea datelor existente.

Revision ID: b9d4f2a6c183
Revises: a7c3e91d5b28
Create Date: 2026-12-25

"""
from alembic import op
import sqlalchemy as sa


revision = "b9d4f2a6c183"
down_revision = "a7c3e91d5b28"
branch_labels = None
depends_on = None


def _columns(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade():
    if "mode" not in _columns("scraping_jobs"):
        with op.batch_alter_table("scraping_jobs") as batch:
            batch.add_column(sa.Column("mode", sa.String(length=20), nullable=False, server_default="full"))


def downgrade():
    if "mode" in _columns("scraping_jobs"):
        with op.batch_alter_table("scraping_jobs") as batch:
            batch.drop_column("mode")
