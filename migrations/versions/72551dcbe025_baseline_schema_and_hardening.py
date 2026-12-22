"""baseline schema and hardening

Revision ID: 72551dcbe025
Revises: 
Create Date: 2026-05-19 12:56:22.904735

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = '72551dcbe025'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    from app import models  # noqa: F401
    from app.extensions import db

    db.metadata.create_all(bind=op.get_bind())


def downgrade():
    from app import models  # noqa: F401
    from app.extensions import db

    db.metadata.drop_all(bind=op.get_bind())
