"""Record evaluated model versions and issued forecasts."""

from alembic import op

revision = "0004_forecasts"
down_revision = "0003_market_quotes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.ml_models (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            model_name text NOT NULL,
            version text NOT NULL,
            dataset_version text NOT NULL,
            trained_at timestamptz NOT NULL,
            artifact_path text,
            feature_config jsonb NOT NULL,
            CONSTRAINT uq_ml_model_version UNIQUE (model_name, version)
        )
    """)
    op.execute("""
        CREATE TABLE goldwise.model_metrics (
            model_id bigint PRIMARY KEY REFERENCES goldwise.ml_models,
            test_start date NOT NULL,
            test_end date NOT NULL CHECK (test_end >= test_start),
            sample_count integer NOT NULL CHECK (sample_count > 0),
            validation jsonb NOT NULL,
            test jsonb NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE goldwise.predictions (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            model_id bigint NOT NULL REFERENCES goldwise.ml_models,
            product_id uuid NOT NULL REFERENCES goldwise.gold_products,
            base_price_id bigint NOT NULL REFERENCES goldwise.market_prices,
            predicted_price numeric(20, 2) NOT NULL CHECK (predicted_price > 0 AND predicted_price <> 'NaN'),
            issued_at timestamptz NOT NULL DEFAULT statement_timestamp(),
            target_date date NOT NULL,
            target_at timestamptz NOT NULL,
            actual_price_id bigint REFERENCES goldwise.market_prices,
            CHECK (issued_at < target_at),
            CONSTRAINT uq_prediction_period UNIQUE (model_id, product_id, target_date)
        )
    """)
    op.execute("CREATE INDEX ix_predictions_product_period ON goldwise.predictions (product_id, target_date DESC)")
    op.execute("REVOKE ALL ON goldwise.ml_models, goldwise.model_metrics, goldwise.predictions FROM PUBLIC, anon, authenticated, service_role")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA goldwise FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise forecast schema.")
