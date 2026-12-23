# Commerce REST API Specification

**Base path:** `/api`  
**Authentication:** `Authorization: Bearer <token>` except signup/login and explicitly public endpoints.

## 1. Conventions

- JSON request and response.
- Use R001-style restaurant IDs and D0001-style dish IDs externally. Use UUIDs for generated resources. Input budget and max_price are INR rupees.
- ISO-8601 timestamps.
- Money represented as integer paise in API responses, with a formatted INR string for display.
- Errors: `{ "error": { "code": "...", "message": "...", "details": {} } }`.
- Pagination: `limit`, `cursor`; cap page size.

## 2. Required evaluation endpoint

### POST `/api/eval/token`

Request:
```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Mumbai",
  "budget": 500
}
```

Response `201`:
```json
{ "token": "opaque-random-token" }
```

Creates a fresh user and profile for every valid request. `diet` enum exactly `veg|jain|eggetarian|nonveg`. Validate city and budget. Use a cryptographically secure token, store only its hash, and return the raw token once. Disable or protect this endpoint outside evaluation environments.

## 3. Identity/profile

- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/me`
- `PATCH /api/me/profile`

Use the [dataset defaults](DATASET.md) for evaluation users. Normal profiles include latitude and longitude. Profile fields include display name, address, city, diet, allergens, default budget.

## 4. Catalogue

### GET `/api/restaurants`
Query: `city`, `cuisine`, `veg_only`, `min_rating`, `max_price`, `max_eta_minutes`, `open_now`, `limit`, `cursor`.

Response includes restaurant ID/name/cuisine/rating/open status, estimated prep/travel/total ETA and safe summary.

### GET `/api/restaurants/{restaurant_id}/menu`
Returns menu items with ID, name, price, vegetarian/egg/Jain flags, spice level, allergen status/list, prep time and availability.

## 5. Cart

- `POST /api/cart/items` — use the add_to_cart schema in [tools.json](tools.json), including constraints, operations and expected_version
- `GET /api/cart`
- `PATCH /api/cart/items/{item_id}` — `{ "quantity": 2 }`
- `DELETE /api/cart/items/{item_id}`
- `DELETE /api/cart` — clear active cart

All cart routes derive user from bearer token. Do not accept `user_id` from body.

## 6. Preview and orders

- `POST /api/orders/preview` — accepts {} or approved_total_paise under the [checkout protocol](MCP_SPEC.md).
- `POST /api/orders` — `{ "confirmation_id": "...", "idempotency_key": "..." }`
- `GET /api/orders/{order_id}`
- `GET /api/orders/{order_id}/track`
- `POST /api/orders/{order_id}/cancel`

Use the corresponding [MCP schemas](tools.json) for commerce JSON bodies and success payloads. For GET routes decode query parameters to their typed equivalents. For path IDs bind them from the route. PATCH sets absolute quantity, DELETE removes a line or clears the cart and constraints. All mutations invalidate quotes. The order lookup returns the tracking payload. Optional idempotency_key and challenge_id follow [checkout](MCP_SPEC.md). Return 409 with error.details.challenge_id and total_paise on HIGH_VALUE_CONFIRMATION_REQUIRED. Return 422 with itemized totals and requires_high_value_ack on BUDGET_EXCEEDED. Never issue a confirmation on budget failure.

Use 401 for invalid credentials, 403 for policy denials, 404 for inaccessible resources, 409 for state conflicts, 422 for invalid arguments, 429 for rate limiting and 500 with a correlation ID for unexpected failures. Reject caller-supplied identity and price fields.

## Identity and chat

Signup accepts email, password and profile. Login accepts email and password. Both issue a bearer token with expires_at. POST /api/auth/logout revokes it. GET /api/me returns the current profile. PATCH /api/me/profile accepts only changed profile fields and invalidates active previews. Require city, address, coordinates, diet, allergens and default budget for ordinary signup.

POST /api/chat accepts conversation_id (optional UUID on first turn), message_id (unique UUID) and text (1–2000 characters). Authenticate before streaming SSE. Emit conversation, tool_start, tool_end, text_delta, cart, preview, order and done events as applicable. Each carries conversation_id and sequence. Emit error with a stable code on failure. Include tool name, redacted summary, status and duration on completion. Only the trusted runtime sees confirmation secrets. Deduplicate message IDs and refresh cart after reconnect.
