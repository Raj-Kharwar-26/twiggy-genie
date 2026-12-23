"""Single-use previews, immutable receipts and lifecycle history."""
from alembic import op

revision = "0004_orders"
down_revision = "0003_cart"


def upgrade():
    op.execute("""
        CREATE TABLE order_quotes (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            cart_id uuid NOT NULL REFERENCES carts ON DELETE CASCADE,
            cart_version bigint NOT NULL, profile_version bigint NOT NULL,
            confirmation_hash text UNIQUE NOT NULL, quote_snapshot jsonb NOT NULL,
            approved_total_paise bigint, challenge_hash text UNIQUE,
            challenge_expires_at timestamptz, challenge_key_hash text,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            expires_at timestamptz NOT NULL, consumed_at timestamptz, invalidated_at timestamptz,
            UNIQUE(user_id,id)
        )
    """)
    op.execute("""CREATE UNIQUE INDEX ux_pending_quote ON order_quotes(user_id)
                  WHERE invalidated_at IS NULL AND consumed_at IS NULL""")
    op.execute("""
        CREATE TABLE orders (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id uuid NOT NULL REFERENCES users ON DELETE CASCADE,
            quote_id uuid UNIQUE NOT NULL,
            restaurant_id uuid NOT NULL REFERENCES restaurants,
            status text NOT NULL CHECK (status IN
                ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
            delivery_address_snapshot jsonb NOT NULL,
            subtotal_paise bigint NOT NULL, fees_paise bigint NOT NULL, tax_paise bigint NOT NULL,
            total_paise bigint NOT NULL CHECK (total_paise >= 0),
            placed_at timestamptz NOT NULL, next_transition_at timestamptz,
            idempotency_key_hash text, request_digest text,
            UNIQUE(user_id,idempotency_key_hash),
            FOREIGN KEY(user_id,quote_id) REFERENCES order_quotes(user_id,id) ON DELETE CASCADE
        )
    """)
    op.create_index("ix_orders_due", "orders", ["next_transition_at"])
    op.create_index("ix_orders_owner", "orders", ["user_id", "placed_at"])
    op.execute("""
        CREATE TABLE order_items (
            order_id uuid REFERENCES orders ON DELETE CASCADE,
            dish_id uuid REFERENCES dishes,
            dish_name_snapshot text NOT NULL, quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
            unit_price_paise bigint NOT NULL, line_total_paise bigint NOT NULL,
            attributes_snapshot jsonb NOT NULL, PRIMARY KEY(order_id,dish_id)
        )
    """)
    op.execute("""
        CREATE TABLE order_events (
            id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            order_id uuid NOT NULL REFERENCES orders ON DELETE CASCADE,
            from_status text, to_status text NOT NULL, actor_type text NOT NULL,
            reason text, created_at timestamptz NOT NULL,
            UNIQUE(order_id,to_status)
        )
    """)


def downgrade():
    for name in ("order_events", "order_items", "orders", "order_quotes"):
        op.drop_table(name)
