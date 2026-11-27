"""Add the SJC bar product identified by the workspace's HCM source metadata."""

from alembic import op

revision = "0002_sjc_catalog"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        INSERT INTO goldwise.gold_products (name, brand, gold_type, region)
        VALUES ('Vàng miếng SJC 1L/10L/1KG', 'SJC', 'Vàng miếng', 'TP. Hồ Chí Minh')
        ON CONFLICT ON CONSTRAINT uq_gold_products_identity DO NOTHING
    """)


def downgrade() -> None:
    raise RuntimeError("Use a reviewed forward migration to change the GoldWise catalog.")
