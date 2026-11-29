"""Store revocable browser sessions for GoldWise accounts."""

from alembic import op

revision = "0005_auth_sessions"
down_revision = "0004_forecasts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.auth_sessions (
            token_hash bytea PRIMARY KEY CHECK (octet_length(token_hash) = 32),
            user_id uuid NOT NULL REFERENCES goldwise.users(id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX ix_auth_sessions_user_expiry ON goldwise.auth_sessions (user_id, expires_at)")
    op.execute("ALTER TABLE goldwise.auth_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.auth_sessions FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise session schema.")
