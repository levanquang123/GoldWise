from sqlalchemy import BigInteger, Column, Date, DateTime, FetchedValue, Identity, Integer, LargeBinary, MetaData, Numeric, Table, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB

metadata = MetaData(schema="goldwise")
users = Table(
    "users", metadata,
    Column("id", Uuid, primary_key=True, server_default=FetchedValue()),
    Column("email", Text),
    Column("full_name", Text),
    Column("password_hash", Text),
    Column("created_at", DateTime(timezone=True)),
)
auth_sessions = Table(
    "auth_sessions", metadata,
    Column("token_hash", LargeBinary, primary_key=True),
    Column("user_id", Uuid),
    Column("expires_at", DateTime(timezone=True)),
)
products = Table(
    "gold_products", metadata,
    Column("id", Uuid, primary_key=True, server_default=FetchedValue()),
    Column("name", Text),
    Column("brand", Text),
    Column("gold_type", Text),
    Column("region", Text),
)
transactions = Table(
    "transactions", metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("user_id", Uuid),
    Column("product_id", Uuid),
    Column("type", Text),
    Column("quantity_gram", Numeric(20, 6)),
    Column("unit_price", Numeric(20, 6)),
    Column("fee", Numeric(20, 2)),
    Column("transaction_date", Date),
)
market_prices = Table(
    "market_prices", metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("product_id", Uuid),
    Column("source", Text),
    Column("business_date", Date),
    Column("observed_at", DateTime(timezone=True)),
    Column("available_at", DateTime(timezone=True)),
    Column("buy_price", Numeric(20, 2)),
    Column("sell_price", Numeric(20, 2)),
)
external_prices = Table(
    "external_market_data", metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("series_code", Text),
    Column("source", Text),
    Column("business_date", Date),
    Column("observed_at", DateTime(timezone=True)),
    Column("available_at", DateTime(timezone=True)),
    Column("value", Numeric(20, 8)),
)
ml_models = Table(
    "ml_models", metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("model_name", Text),
    Column("version", Text),
    Column("dataset_version", Text),
    Column("trained_at", DateTime(timezone=True)),
    Column("artifact_path", Text),
    Column("feature_config", JSONB),
)
model_metrics = Table(
    "model_metrics", metadata,
    Column("model_id", BigInteger, primary_key=True),
    Column("test_start", Date),
    Column("test_end", Date),
    Column("sample_count", Integer),
    Column("validation", JSONB),
    Column("test", JSONB),
)
predictions = Table(
    "predictions", metadata,
    Column("id", BigInteger, Identity(always=True), primary_key=True),
    Column("model_id", BigInteger),
    Column("product_id", Uuid),
    Column("base_price_id", BigInteger),
    Column("predicted_price", Numeric(20, 2)),
    Column("predicted_sell_price", Numeric(20, 2)),
    Column("publication_date", Date),
    Column("issued_at", DateTime(timezone=True), server_default=FetchedValue()),
    Column("target_date", Date),
    Column("target_at", DateTime(timezone=True)),
    Column("actual_price_id", BigInteger),
)
forecast_daily_fetches = Table(
    "forecast_daily_fetches", metadata,
    Column("publication_date", Date, primary_key=True),
)
rolling_model_bundles = Table(
    "rolling_model_bundles", metadata,
    Column("version", Text, primary_key=True),
    Column("sha256", Text),
    Column("artifact", LargeBinary),
    Column("evaluation", JSONB),
)
shadow_forecasts = Table(
    "shadow_forecasts", metadata,
    Column("policy", Text, primary_key=True),
    Column("product_id", Uuid, primary_key=True),
    Column("target_date", Date, primary_key=True),
    Column("target_at", DateTime(timezone=True)),
    Column("cutoff_at", DateTime(timezone=True)),
    Column("issued_at", DateTime(timezone=True)),
    Column("input_available_at", DateTime(timezone=True)),
    Column("base_price_id", BigInteger),
    Column("naive_price", Numeric(20, 2)),
    Column("candidate_price", Numeric(20, 2)),
)
