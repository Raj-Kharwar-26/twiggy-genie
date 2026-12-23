# Low-Level Design (LLD)

## 1. Package structure

```text
services/commerce/app/
├── main.py
├── auth/
│   ├── routes.py
│   ├── service.py
│   └── dependencies.py
├── catalogue/
│   ├── models.py
│   ├── repository.py
│   ├── service.py
│   └── schemas.py
├── policy/
│   ├── evaluator.py
│   ├── allergens.py
│   └── diets.py
├── carts/
│   ├── repository.py
│   ├── service.py
│   └── schemas.py
├── quotes/
│   ├── service.py
│   └── schemas.py
├── orders/
│   ├── service.py
│   ├── lifecycle.py
│   └── schemas.py
└── common/
    ├── errors.py
    ├── money.py
    └── ids.py
```

## 2. Core domain objects

- `User`: identity, status and timestamps.
- `UserProfile`: city, delivery address, diet, allergens, default budget.
- `Restaurant`: location, opening state/hours, cuisine, rating.
- `Dish`: price, prep time, dietary flags, spice level, allergens and data completeness.
- `Cart`: user-owned active cart with monotonically increasing version.
- `CartItem`: dish, quantity and selected options.
- `OrderQuote`: immutable preview snapshot, user, cart version, expiry and consumed timestamp.
- `Order`: order state, address snapshot, price snapshot and lifecycle timestamps.
- `OrderItem`: immutable purchased item snapshot.
- `OrderEvent`: append-only state transition audit.
- `AccessToken`: token hash, user, expiry and revocation.
- `ImportBatch`: dataset version, hash, counts and validation report.

## 3. Service interfaces (illustrative)

```python
class PolicyEvaluator:
    def evaluate_dish(self, profile, dish, request_constraints) -> PolicyResult: ...

class RestaurantSearchService:
    def search(self, user_context, filters) -> list[RestaurantResult]: ...

class CartService:
    def add_item(self, user_id, dish_id, quantity=None, operation="add", replace_dish_id=None, expected_version=None, constraints=None) -> Cart: ...
    def get_active_cart(self, user_id) -> Cart: ...

class QuoteService:
    def preview(self, user_id, cart_id, approved_total_paise=None) -> OrderPreview: ...

class OrderService:
    def place(self, user_id, confirmation_id, challenge_id=None, idempotency_key=None) -> Order: ...
    def cancel(self, user_id, order_id, reason=None) -> Order: ...
    def track(self, user_id, order_id) -> OrderStatus: ...
```

All repository queries for user-owned resources include `user_id` in the predicate. Do not fetch by resource ID and authorize later as the only protection.

## 4. Policy evaluation algorithm

```text
evaluate_dish(profile, dish, request):
    reasons = []
    merge profile with persisted constraints using DATASET.md
    reject unknown classifications and unsupported exclusions

    if dish is unavailable:
        reasons += DISH_UNAVAILABLE

    if profile.diet == jain and (dish.veg_type != veg or dish.jain_friendly != true):
        reasons += DIET_RESTRICTION

    else if profile.diet == veg and dish.veg_type != veg:
        reasons += DIET_RESTRICTION

    else if profile.diet == eggetarian and dish contains meat/fish:
        reasons += DIET_RESTRICTION

    for allergen in profile.allergens:
        if allergen is present in dish allergens:
            reasons += ALLERGEN_RESTRICTION
        else if allergen status is unknown/incomplete:
            reasons += ALLERGEN_DATA_UNKNOWN

    return eligible = (reasons is empty), reasons
```

This is conceptual pseudocode. Implement canonical allergen aliases, explicit `UNKNOWN` status and source-specific mapping. Use the simulation interpretation in [DATASET.md](DATASET.md).

## 5. Quote generation

1. Load active cart for authenticated user.
2. Load restaurant and dishes.
3. Revalidate open status and item availability.
4. Re-run policy for every dish.
5. Calculate monetary totals using Decimal/paise.
6. Compare total with profile budget and request budget.
7. Apply hard caps and the exact-total exception in [MCP_SPEC.md](MCP_SPEC.md).
8. If total > ₹2,000, set `requires_high_value_ack`.
9. Persist quote snapshot and hash of a cryptographically random confirmation ID.
10. Return the raw confirmation ID once; never log it.

## 6. Order placement transaction

```text
BEGIN
  check matching idempotent receipt first
  lock active cart, profile and quote in that order
  verify latest quote, profile version, destination and constraints
  verify quote belongs to authenticated user
  verify not expired and not consumed
  verify confirmation token hash
  verify cart version matches quote.cart_version
  verify order has not already been created from quote
  revalidate restaurant/dishes/policy/price
  if high value and no challenge yet: reject unsolicited challenge or commit challenge only and return HIGH_VALUE_CONFIRMATION_REQUIRED
  if high value: verify unexpired challenge hash and record acknowledgement
  INSERT order from immutable quote snapshot
  INSERT order items
  UPDATE quote SET consumed_at = now()
  UPDATE cart SET status = CHECKED_OUT
  INSERT order event PLACED
COMMIT
```

Any failed check rolls back the transaction. A retry with the same consumed confirmation must return a safe conflict or the already-created order only when the idempotency key and user match.

## 7. Order lifecycle

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    PLACED --> CANCELLED
    ACCEPTED --> PREPARING
    ACCEPTED --> CANCELLED
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

These cancellation edges are the simulation policy. No transition may skip a required state.

## 8. Worker algorithm

- Select due orders whose next transition is eligible.
- Claim with row-level lock/lease.
- Verify current state has not changed.
- Append one `OrderEvent` and update order state/timestamp in one transaction.
- Release claim.
- Repeat on next tick.
- In test mode, provide a deterministic `advance_order(order_id)` operation rather than relying on sleeps.

## 9. Agent state

Suggested graph nodes:
- `parse_intent`
- `resolve_profile_constraints`
- `decide_clarify_or_search`
- `search_restaurants`
- `inspect_menu`
- `select_eligible_items`
- `mutate_cart`
- `preview`
- `await_user_confirmation`
- `place_order`
- `track_or_report`

The graph must stop at `await_user_confirmation`; no autonomous edge may jump from preview to placement. A new user message must be checked against the exact preview awaiting confirmation.

## 10. Concurrency

- Cart mutations use optimistic version checks or row locks.
- Every mutation increments cart version.
- Preview records cart version and quote snapshot.
- Any subsequent mutation invalidates old quote.
- Placement locks quote and cart.
- Unique constraint on `orders.quote_id` prevents duplicate orders.
