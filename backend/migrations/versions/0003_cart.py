"""Versioned, single-restaurant carts."""
from alembic import op

revision = "0003_cart"
down_revision = "0002_catalogue"


def upgrade():
    op.execute("""
        CREATE TABLE carts (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            restaurant_id uuid REFERENCES restaurants,
            status text NOT NULL DEFAULT 'ACTIVE'
                CHECK (status IN ('ACTIVE','CHECKED_OUT','ABANDONED')),
            version bigint NOT NULL DEFAULT 0 CHECK (version >= 0),
            constraints jsonb NOT NULL DEFAULT '{}',
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE UNIQUE INDEX ux_active_cart ON carts(user_id) WHERE status='ACTIVE'")
    op.execute("""
        CREATE TABLE cart_items (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            cart_id uuid NOT NULL REFERENCES carts ON DELETE CASCADE,
            dish_id uuid NOT NULL REFERENCES dishes,
            quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
            unit_price_paise bigint NOT NULL CHECK (unit_price_paise >= 0),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            UNIQUE(cart_id, dish_id)
        )
    """)


def downgrade():
    op.drop_table("cart_items")
    op.drop_table("carts")
