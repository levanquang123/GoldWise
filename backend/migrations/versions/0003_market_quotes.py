"""Store attributed market quotes."""

from alembic import op

revision = "0003_market_quotes"
down_revision = "0002_sjc_catalog"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE goldwise.market_prices (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            product_id uuid NOT NULL REFERENCES goldwise.gold_products,
            source text NOT NULL,
            business_date date NOT NULL,
            observed_at timestamptz,
            available_at timestamptz NOT NULL DEFAULT now(),
            buy_price numeric(20, 2) NOT NULL CHECK (buy_price > 0 AND buy_price <> 'NaN'),
            sell_price numeric(20, 2) NOT NULL CHECK (sell_price >= buy_price AND sell_price <> 'NaN'),
            CHECK (observed_at IS NULL OR observed_at <= available_at),
            CONSTRAINT uq_market_quote UNIQUE NULLS NOT DISTINCT
                (product_id, source, business_date, observed_at)
        )
    """)
    op.execute("""
        CREATE INDEX ix_market_prices_latest ON goldwise.market_prices
            (product_id, source, observed_at DESC NULLS LAST)
    """)
    op.execute("""
        CREATE TABLE goldwise.external_market_data (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            series_code text NOT NULL,
            source text NOT NULL,
            business_date date NOT NULL,
            observed_at timestamptz,
            available_at timestamptz NOT NULL DEFAULT now(),
            value numeric(20, 8) NOT NULL CHECK (value > 0 AND value <> 'NaN'),
            CHECK (observed_at IS NULL OR observed_at <= available_at),
            CONSTRAINT uq_external_quote UNIQUE NULLS NOT DISTINCT
                (series_code, source, business_date, observed_at, value)
        )
    """)
    op.execute("""
        CREATE INDEX ix_external_market_latest ON goldwise.external_market_data
            (series_code, source, business_date DESC, observed_at DESC NULLS LAST, id DESC)
    """)
    op.execute("REVOKE ALL ON goldwise.market_prices, goldwise.external_market_data FROM PUBLIC, anon, authenticated, service_role")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA goldwise FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise market schema.")
