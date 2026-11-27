"""Create GoldWise's foundational PostgreSQL schema."""

from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA goldwise")
    op.execute("REVOKE ALL ON SCHEMA goldwise FROM PUBLIC, anon, authenticated, service_role")
    op.execute("""
        CREATE TABLE goldwise.users (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            email text NOT NULL,
            password_hash text NOT NULL,
            full_name text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT ck_users_email_nonblank CHECK (btrim(email) <> ''),
            CONSTRAINT ck_users_full_name_nonblank CHECK (btrim(full_name) <> '')
        )
    """)
    op.execute("CREATE UNIQUE INDEX uq_users_email ON goldwise.users (lower(btrim(email)))")
    op.execute("""
        CREATE TABLE goldwise.gold_products (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            name text NOT NULL,
            brand text NOT NULL,
            gold_type text NOT NULL,
            region text NOT NULL,
            CONSTRAINT uq_gold_products_identity UNIQUE (name, brand, gold_type, region)
        )
    """)
    op.execute("""
        CREATE TABLE goldwise.transactions (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES goldwise.users,
            product_id uuid NOT NULL REFERENCES goldwise.gold_products,
            type text NOT NULL CONSTRAINT ck_transactions_type CHECK (type IN ('BUY', 'SELL')),
            quantity_gram numeric(20, 6) NOT NULL
                CONSTRAINT ck_transactions_quantity CHECK (quantity_gram > 0 AND quantity_gram <> 'NaN'),
            unit_price numeric(20, 6) NOT NULL
                CONSTRAINT ck_transactions_unit_price CHECK (unit_price > 0 AND unit_price <> 'NaN'),
            fee numeric(20, 2) NOT NULL DEFAULT 0
                CONSTRAINT ck_transactions_fee CHECK (fee >= 0 AND fee <> 'NaN'),
            transaction_date date NOT NULL
        )
    """)
    op.execute("""
        CREATE INDEX ix_transactions_user_product_date
        ON goldwise.transactions (user_id, product_id, transaction_date, id)
    """)
    op.execute("ALTER TABLE goldwise.users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE goldwise.transactions ENABLE ROW LEVEL SECURITY")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA goldwise FROM PUBLIC, anon, authenticated, service_role")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA goldwise FROM PUBLIC, anon, authenticated, service_role")
    op.execute("REVOKE ALL ON public.goldwise_alembic_version FROM PUBLIC, anon, authenticated, service_role")


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise schema.")
