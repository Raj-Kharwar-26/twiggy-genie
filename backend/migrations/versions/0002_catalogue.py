"""Import history and v1 catalogue."""
from alembic import op

revision = "0002_catalogue"
down_revision = "0001_identity"


def upgrade():
    op.execute("""
        CREATE TABLE import_batches (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            source_name text NOT NULL, source_version text NOT NULL,
            source_sha256 text NOT NULL, importer_version integer NOT NULL,
            mapping_version integer NOT NULL, status text NOT NULL,
            started_at timestamptz NOT NULL DEFAULT now(), completed_at timestamptz,
            restaurants_seen integer NOT NULL, dishes_seen integer NOT NULL,
            rejected_rows integer NOT NULL, validation_report jsonb NOT NULL
        )
    """)
    op.execute("""
        CREATE TABLE restaurants (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(), source_id text UNIQUE NOT NULL,
            name text NOT NULL, city text NOT NULL, cuisines text[] NOT NULL,
            latitude numeric(9,6) NOT NULL, longitude numeric(9,6) NOT NULL,
            rating numeric(2,1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
            is_open boolean NOT NULL, price_band integer NOT NULL CHECK (price_band BETWEEN 1 AND 4),
            opening_hours jsonb NOT NULL, description text NOT NULL,
            import_batch_id uuid NOT NULL REFERENCES import_batches, source_payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE dishes (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(), source_id text UNIQUE NOT NULL,
            restaurant_id uuid NOT NULL REFERENCES restaurants, name text NOT NULL,
            price_paise bigint NOT NULL CHECK (price_paise >= 0),
            veg_type text NOT NULL CHECK (veg_type IN ('veg','egg','nonveg')),
            rating numeric(2,1) NOT NULL CHECK (rating BETWEEN 0 AND 5),
            is_jain_friendly boolean NOT NULL, spice_level integer NOT NULL CHECK (spice_level BETWEEN 0 AND 5),
            allergens text[], allergen_status text NOT NULL CHECK (allergen_status IN ('KNOWN','UNKNOWN','PARTIAL')),
            prep_time_minutes integer NOT NULL CHECK (prep_time_minutes >= 0),
            is_available boolean NOT NULL DEFAULT true,
            import_batch_id uuid NOT NULL REFERENCES import_batches, source_payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.create_index("ix_restaurants_city_open", "restaurants", ["city", "is_open"])
    op.create_index("ix_restaurants_cuisines", "restaurants", ["cuisines"], postgresql_using="gin")
    op.create_index("ix_dishes_venue_available", "dishes", ["restaurant_id", "is_available"])
    op.create_index("ix_dishes_price", "dishes", ["price_paise"])
    op.create_index("ix_dishes_diet", "dishes", ["veg_type", "is_jain_friendly"])
    op.create_index("ix_dishes_allergens", "dishes", ["allergens"], postgresql_using="gin")


def downgrade():
    op.drop_table("dishes")
    op.drop_table("restaurants")
    op.drop_table("import_batches")
