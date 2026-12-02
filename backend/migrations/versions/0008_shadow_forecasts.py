"""Record private evening forecasts without changing the public forecast history."""

from alembic import op

revision = "0008_shadow_forecasts"
down_revision = "0007_assistant_confirmations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.shadow_forecasts (
            policy text NOT NULL,
            product_id uuid NOT NULL REFERENCES goldwise.gold_products(id),
            target_date date NOT NULL,
            target_at timestamptz NOT NULL,
            cutoff_at timestamptz NOT NULL,
            issued_at timestamptz NOT NULL,
            input_available_at timestamptz NOT NULL,
            base_price_id bigint NOT NULL REFERENCES goldwise.market_prices(id),
            naive_price numeric(20,2) NOT NULL CHECK (naive_price > 0),
            candidate_price numeric(20,2) NOT NULL CHECK (candidate_price > 0),
            PRIMARY KEY (policy, product_id, target_date),
            CHECK (input_available_at <= cutoff_at AND cutoff_at <= issued_at AND issued_at < target_at)
        )
    """)
    op.execute("ALTER TABLE goldwise.shadow_forecasts ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.shadow_forecasts FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change private forecast records.")
