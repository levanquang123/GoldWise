"""Persist the transaction assistant's request quotas."""

from alembic import op

revision = "0006_trade_chat_quota"
down_revision = "0005_auth_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.trade_chat_quota (
            bucket text PRIMARY KEY,
            usage_day date NOT NULL,
            requests integer NOT NULL CHECK (requests > 0),
            last_at timestamptz NOT NULL
        )
    """)
    op.execute("ALTER TABLE goldwise.trade_chat_quota ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.trade_chat_quota FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise assistant quota.")
