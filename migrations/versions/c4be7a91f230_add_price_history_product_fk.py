"""enforce price history product ownership

Revision ID: c4be7a91f230
Revises: 1dc7d52a89f1
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "c4be7a91f230"
down_revision = "1dc7d52a89f1"
branch_labels = None
depends_on = None

FK_NAME = "fk_price_history_product_id_competitor_products"


def upgrade():
    bind = op.get_bind()
    orphan_count = bind.execute(sa.text(
        "SELECT COUNT(*) FROM price_history AS history "
        "LEFT JOIN competitor_products AS product ON product.id = history.product_id "
        "WHERE product.id IS NULL"
    )).scalar_one()
    if orphan_count:
        raise RuntimeError(
            "Migration stopped: price_history contains rows without a product. "
            "Reconcile those rows before retrying."
        )

    foreign_keys = sa.inspect(bind).get_foreign_keys("price_history")
    if not any(foreign_key.get("name") == FK_NAME for foreign_key in foreign_keys):
        with op.batch_alter_table("price_history", schema=None) as batch_op:
            batch_op.create_foreign_key(
                FK_NAME,
                "competitor_products",
                ["product_id"],
                ["id"],
                ondelete="CASCADE",
            )


def downgrade():
    bind = op.get_bind()
    foreign_keys = sa.inspect(bind).get_foreign_keys("price_history")
    if any(foreign_key.get("name") == FK_NAME for foreign_key in foreign_keys):
        with op.batch_alter_table("price_history", schema=None) as batch_op:
            batch_op.drop_constraint(FK_NAME, type_="foreignkey")
