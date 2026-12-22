"""add app settings, mcp agents and mcp calls

Zona Setări și serverul MCP: setările cheie–valoare, agenții AI (token stocat ca hash, drepturi proprii) și
jurnalul apelurilor MCP (fără argumente). Aditivă: creează doar tabele noi.

Revision ID: e3a7f0c4d915
Revises: c71d5e09a8f2
Create Date: 2026-12-22

"""
from alembic import op
import sqlalchemy as sa


revision = "e3a7f0c4d915"
down_revision = "c71d5e09a8f2"
branch_labels = None
depends_on = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "app_settings" not in existing:
        op.create_table(
            "app_settings",
            sa.Column("key", sa.String(length=80), primary_key=True),
            sa.Column("value", sa.Text(), nullable=True),
            sa.Column("updated_by", sa.String(length=80), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
    if "mcp_agents" not in existing:
        op.create_table(
            "mcp_agents",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.String(length=80), nullable=False, unique=True),
            sa.Column("description", sa.String(length=255), nullable=True),
            sa.Column("scope", sa.String(length=20), nullable=False),
            sa.Column("token_hash", sa.String(length=64), nullable=False),
            sa.Column("token_hint", sa.String(length=24), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False),
            sa.Column("created_by", sa.String(length=80), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("token_created_at", sa.DateTime(), nullable=False),
            sa.Column("last_used_at", sa.DateTime(), nullable=True),
            sa.Column("last_ip", sa.String(length=64), nullable=True),
        )
        op.create_index("ix_mcp_agents_token_hash", "mcp_agents", ["token_hash"], unique=True)
    if "mcp_calls" not in existing:
        op.create_table(
            "mcp_calls",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("agent_name", sa.String(length=80), nullable=True),
            sa.Column("method", sa.String(length=40), nullable=False),
            sa.Column("tool", sa.String(length=80), nullable=True),
            sa.Column("ok", sa.Boolean(), nullable=False),
            sa.Column("error_code", sa.String(length=60), nullable=True),
            sa.Column("duration_ms", sa.Integer(), nullable=True),
            sa.Column("client_ip", sa.String(length=64), nullable=True),
        )
        op.create_index("ix_mcp_calls_created_at", "mcp_calls", ["created_at"])
        op.create_index("ix_mcp_calls_agent_name", "mcp_calls", ["agent_name"])
        op.create_index("ix_mcp_calls_tool", "mcp_calls", ["tool"])


def downgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("mcp_calls", "mcp_agents", "app_settings"):
        if table in existing:
            op.drop_table(table)
