"""add source_type to competitors

Revision ID: 1dc7d52a89f1
Revises: 72551dcbe025
Create Date: 2026-05-19 13:08:02.665842

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '1dc7d52a89f1'
down_revision = '72551dcbe025'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("competitors")}
    indexes = {index["name"] for index in inspector.get_indexes("competitors")}

    if "source_type" not in columns:
        with op.batch_alter_table("competitors", schema=None) as batch_op:
            batch_op.add_column(
                sa.Column(
                    "source_type",
                    sa.String(length=20),
                    nullable=False,
                    server_default="competitor",
                )
            )
        with op.batch_alter_table("competitors", schema=None) as batch_op:
            batch_op.alter_column(
                "source_type",
                server_default=None,
                existing_type=sa.String(length=20),
                existing_nullable=False,
            )

    if "ix_competitors_source_type" not in indexes:
        with op.batch_alter_table("competitors", schema=None) as batch_op:
            batch_op.create_index("ix_competitors_source_type", ["source_type"], unique=False)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("competitors")}
    indexes = {index["name"] for index in inspector.get_indexes("competitors")}

    with op.batch_alter_table("competitors", schema=None) as batch_op:
        if "ix_competitors_source_type" in indexes:
            batch_op.drop_index("ix_competitors_source_type")
        if "source_type" in columns:
            batch_op.drop_column("source_type")
