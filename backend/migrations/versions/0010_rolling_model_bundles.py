"""Store versioned inference bundles privately, independent of release hosting."""

from alembic import op

revision = "0010_rolling_model_bundles"
down_revision = "0009_rolling_forecasts"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE goldwise.rolling_model_bundles (
            version text PRIMARY KEY,
            sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
            artifact bytea NOT NULL,
            evaluation jsonb NOT NULL
        )
    """)
    op.execute("ALTER TABLE goldwise.rolling_model_bundles ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.rolling_model_bundles FROM PUBLIC, anon, authenticated, service_role")


def downgrade():
    raise RuntimeError("Keep registered model bundles when rolling back the application.")
