"""Record completed assistant confirmations atomically with ledger changes."""

from alembic import op

revision = "0007_assistant_confirmations"
down_revision = "0006_trade_chat_quota"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.assistant_confirmations (
            user_id uuid NOT NULL REFERENCES goldwise.users(id) ON DELETE CASCADE,
            operation_id uuid NOT NULL,
            expires_at timestamptz NOT NULL,
            PRIMARY KEY (user_id, operation_id)
        )
    """)
    op.execute("ALTER TABLE goldwise.assistant_confirmations ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.assistant_confirmations FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change assistant confirmations.")
