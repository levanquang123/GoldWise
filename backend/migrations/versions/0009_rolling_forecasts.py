"""Keep each morning's forecast version and limit daily iGold collection."""

from alembic import op

revision = "0009_rolling_forecasts"
down_revision = "0008_shadow_forecasts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE goldwise.predictions
            ADD COLUMN publication_date date,
            ADD COLUMN predicted_sell_price numeric(20, 2),
            ADD CONSTRAINT ck_prediction_publication CHECK (
                publication_date IS NULL OR (
                    publication_date = (issued_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
                    AND target_date BETWEEN publication_date AND publication_date + 2
                )
            ),
            ADD CONSTRAINT ck_prediction_sell_price CHECK (
                predicted_sell_price IS NULL OR (
                    publication_date IS NOT NULL AND predicted_sell_price >= predicted_price
                    AND predicted_sell_price <> 'NaN'
                )
            )
    """)
    op.execute("ALTER TABLE goldwise.predictions DROP CONSTRAINT uq_prediction_period")
    op.execute("""
        ALTER TABLE goldwise.predictions ADD CONSTRAINT uq_prediction_period
            UNIQUE NULLS NOT DISTINCT (model_id, product_id, target_date, publication_date)
    """)
    op.execute("""
        CREATE TABLE goldwise.forecast_daily_fetches (
            publication_date date PRIMARY KEY,
            requested_at timestamptz NOT NULL DEFAULT statement_timestamp()
        )
    """)
    op.execute("ALTER TABLE goldwise.forecast_daily_fetches ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON goldwise.forecast_daily_fetches FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to preserve issued forecast versions.")
