"""Store private assistant conversation history."""

from alembic import op

revision = "0011_chat_history"
down_revision = "0010_rolling_model_bundles"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE goldwise.chat_conversations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES goldwise.users(id) ON DELETE CASCADE,
            title text NOT NULL CHECK (char_length(title) BETWEEN 1 AND 80),
            updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            turns integer NOT NULL DEFAULT 0 CHECK (turns BETWEEN 0 AND 100)
        )
    """)
    op.execute("""
        CREATE INDEX ix_chat_conversations_owner_recent
            ON goldwise.chat_conversations (user_id, updated_at DESC, id DESC)
    """)
    op.execute("""
        CREATE TABLE goldwise.chat_messages (
            conversation_id uuid NOT NULL REFERENCES goldwise.chat_conversations(id) ON DELETE CASCADE,
            turn_number integer NOT NULL CHECK (turn_number BETWEEN 1 AND 100),
            role text NOT NULL CHECK (role IN ('user', 'assistant')),
            content text NOT NULL CHECK (char_length(content) BETWEEN 1 AND 6000),
            context_allowed boolean NOT NULL DEFAULT false CHECK (NOT context_allowed OR role = 'user'),
            PRIMARY KEY (conversation_id, turn_number, role)
        )
    """)
    for table in ("chat_conversations", "chat_messages"):
        op.execute(f"ALTER TABLE goldwise.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON goldwise.{table} FROM PUBLIC, anon, authenticated, service_role")


def downgrade():
    raise RuntimeError("Roll back application code without dropping conversation history.")
