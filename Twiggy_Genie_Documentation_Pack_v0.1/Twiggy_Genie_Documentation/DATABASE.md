# Database Design

## 1. Database choice

PostgreSQL. Use integer paise for all monetary values. Use UTC `timestamptz` for timestamps. Use UUID primary keys unless the dataset requires preserving external IDs; preserve source IDs in dedicated unique columns.

## 2. ER diagram

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o{ ACCESS_TOKENS : owns
    USERS ||--o{ CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    RESTAURANTS ||--o{ DISHES : offers
    DISHES ||--o{ CART_ITEMS : selected
    USERS ||--o{ ORDER_QUOTES : requests
    CARTS ||--o{ ORDER_QUOTES : quoted
    USERS ||--o{ ORDERS : places
    RESTAURANTS ||--o{ ORDERS : fulfils
    ORDER_QUOTES ||--o| ORDERS : creates
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : source
    ORDERS ||--o{ ORDER_EVENTS : records
    IMPORT_BATCHES ||--o{ RESTAURANTS : imports
    IMPORT_BATCHES ||--o{ DISHES : imports
```

## 3. Tables

### users
- `id UUID PK`
- `email CITEXT UNIQUE NULL` (allow test users without email if required)
- `password_hash TEXT NULL`
- `status TEXT CHECK status IN ('ACTIVE','DISABLED')`
- `created_at`, `updated_at`

### user_profiles
- `user_id UUID PK/FK users`
- `display_name TEXT`
- `city TEXT NOT NULL`
- `address_line TEXT`
- `latitude NUMERIC(9,6) NULL`
- `longitude NUMERIC(9,6) NULL`
- `diet TEXT CHECK IN ('veg','jain','eggetarian','nonveg')`
- `allergens TEXT[] NOT NULL DEFAULT '{}'`
- `default_budget_paise BIGINT CHECK >= 0`
- `updated_at`

The required evaluation endpoint maps `budget` rupees to paise after validating a non-negative numeric amount.

- Add profile_version BIGINT NOT NULL DEFAULT 1 to user_profiles. Increment on any profile change.

### access_tokens
- `id UUID PK`
- `user_id UUID FK`
- `token_hash BYTEA UNIQUE`
- `purpose TEXT`
- `expires_at TIMESTAMPTZ`
- `revoked_at TIMESTAMPTZ NULL`
- `created_at`

Never store raw bearer tokens.

### restaurants
- `id UUID PK`
- `source_id TEXT UNIQUE`
- `name TEXT NOT NULL`
- `description TEXT`
- `city TEXT NOT NULL`
- `address TEXT`
- `latitude NUMERIC(9,6) NULL`
- `longitude NUMERIC(9,6) NULL`
- `cuisines TEXT[]`
- `rating NUMERIC(2,1)`
- `is_open BOOLEAN`
- `opening_hours JSONB`
- `import_batch_id UUID FK`
- `source_payload JSONB`
- `created_at`, `updated_at`

- Include price_band INTEGER CHECK BETWEEN 1 AND 4 on restaurants.

### dishes
- `id UUID PK`
- `restaurant_id UUID FK`
- `source_id TEXT`
- `name TEXT NOT NULL`
- `description TEXT`
- `price_paise BIGINT CHECK >= 0`
- `veg_type TEXT NOT NULL CHECK IN (veg, egg, nonveg)`
- `rating NUMERIC(2,1)`
- `is_jain_friendly BOOLEAN NULL`
- `spice_level INTEGER CHECK BETWEEN 0 AND 5`
- `allergens TEXT[] NULL`
- `allergen_status TEXT CHECK IN ('KNOWN','UNKNOWN','PARTIAL')`
- `prep_time_minutes INTEGER CHECK >= 0`
- `is_available BOOLEAN`
- `source_payload JSONB`
- `import_batch_id UUID FK`
- `UNIQUE(source_id)`

Require non-null source IDs. See [source mapping](DATASET.md).

### carts
- `id UUID PK`
- `user_id UUID FK`
- `restaurant_id UUID FK`
- `status TEXT CHECK IN ('ACTIVE','CHECKED_OUT','ABANDONED')`
- `version BIGINT NOT NULL DEFAULT 1`
- `created_at`, `updated_at`
- Partial unique index: one active cart per user.
- Store constraints JSONB, default {}, and enforce one restaurant for all lines.

### cart_items
- `id UUID PK`
- `cart_id UUID FK`
- `dish_id UUID FK`
- `quantity INTEGER CHECK BETWEEN 1 AND 99`
- `unit_price_paise BIGINT CHECK >= 0`
- `created_at`, `updated_at`
- `UNIQUE(cart_id, dish_id)`

### order_quotes
- `id UUID PK`
- `user_id UUID FK`
- `cart_id UUID FK`
- `cart_version BIGINT`
- `confirmation_hash BYTEA UNIQUE`
- `quote_snapshot JSONB NOT NULL`
- `subtotal_paise BIGINT`
- `fees_paise BIGINT`
- `tax_paise BIGINT`
- `total_paise BIGINT`
- `requires_high_value_ack BOOLEAN`
- `high_value_acknowledged_at TIMESTAMPTZ NULL`
- `profile_version BIGINT, approved_total_paise BIGINT NULL, invalidated_at TIMESTAMPTZ NULL`
- `challenge_hash BYTEA UNIQUE, challenge_expires_at TIMESTAMPTZ NULL`
- `expires_at TIMESTAMPTZ`
- `consumed_at TIMESTAMPTZ NULL`
- `created_at`

### orders
- `id UUID PK`
- `public_order_number TEXT UNIQUE`
- `user_id UUID FK`
- `restaurant_id UUID FK`
- `quote_id UUID UNIQUE FK order_quotes`
- `status TEXT CHECK IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')`
- `delivery_address_snapshot JSONB`
- `subtotal_paise`, `fees_paise`, `tax_paise`, `total_paise BIGINT`
- `placed_at`, `accepted_at`, `preparing_at`, `out_for_delivery_at`, `delivered_at`, `cancelled_at`
- `created_at`, `updated_at`

- Add next_transition_at TIMESTAMPTZ, null for terminal orders. Index (status, next_transition_at).

### order_items
- `id UUID PK`
- `order_id UUID FK`
- `dish_id UUID FK NULL`
- `dish_name_snapshot TEXT`
- `quantity INTEGER`
- `unit_price_paise BIGINT`
- `line_total_paise BIGINT`
- `attributes_snapshot JSONB`

### order_events
- `id UUID PK`
- `order_id UUID FK`
- `from_status TEXT NULL`
- `to_status TEXT`
- `actor_type TEXT`
- `actor_id UUID NULL`
- `reason TEXT NULL`
- `created_at`

### import_batches
- `id UUID PK`
- `source_name TEXT`
- `source_version TEXT`
- `source_sha256 TEXT`
- `started_at`, `completed_at`
- `status TEXT`
- `restaurants_seen INTEGER`
- `dishes_seen INTEGER`
- `rejected_rows INTEGER`
- `validation_report JSONB`

## 4. Indexes

- `restaurants(city, is_open)`
- GIN on `restaurants.cuisines`
- `dishes(restaurant_id, is_available)`
- `dishes(price_paise)`
- `dishes(veg_type, is_jain_friendly)`
- GIN on `dishes.allergens`
- `carts(user_id, status)`
- `cart_items(cart_id)`
- `order_quotes(user_id, expires_at)`
- `orders(user_id, created_at DESC)`
- `orders(status, updated_at)`
- `order_events(order_id, created_at)`
- `access_tokens(token_hash)` unique

Add trigram/full-text indexes for name search only after search behaviour is established.

## 5. Data integrity

- Every user-owned query includes authenticated `user_id`.
- `orders.quote_id` is unique.
- Quote consumption and order creation occur in one transaction.
- Cart version increments for every mutation.
- Dish/restaurant source identifiers are unique within their source scope.
- Order item names/prices are snapshotted to preserve historical truth.
- Catalogue raw payload is retained for traceability but is never trusted as executable instruction.

## 6. Import strategy

1. Verify the source against [DATASET.md](DATASET.md).
2. Read the supplied extracted folder without editing it.
3. Validate headers, required fields, types and foreign keys.
4. Normalize enums/allergen aliases with explicit mapping tables.
5. Preserve original source payload and source IDs.
6. Generate a reject report; do not silently drop malformed records.
7. Run dry-run counts and sample comparisons.
8. Import in a transaction or staged batch.
9. Verify expected restaurant/dish counts against challenge README.
10. Store importer version and mapping version in `import_batches`.

## 7. Durable state

- conversations(id, user_id FK, state, pending_quote_id FK nullable, updated_at). Scope checkpoints and unique (conversation_id, message_id) records to their owner. Keep raw confirmation credentials out of checkpoints. Use a short-lived protected runtime cache. After cache loss require fresh preview.
- idempotency_records(user_id FK, operation, key, request_digest, order_id FK, created_at). Unique (user_id, operation, key). Persist with the successful order. Use a keyed digest and exclude raw secrets from logs.
- Store importer_version and mapping_version on import_batches. Use composite foreign keys or transactional checks to match quote, cart and order owners. Keep source, order and quote references non-null where required.
