# Security and Threat Model

## 1. Assets

User identity/profile, addresses, allergens, carts, quote IDs, orders, bearer tokens, model credentials, catalogue integrity and order lifecycle records.

## 2. Threats and controls

| Threat | Example | Required control |
|---|---|---|
| Cross-user access | User A reads User B cart | Derive user from token; user-scoped queries; negative tests |
| Token theft | Bearer token appears in logs | TLS, hash-at-rest, redaction, expiry/revocation |
| Prompt injection | Restaurant description tells agent to ignore allergy | Treat catalogue as data; server-side policy |
| Tool argument abuse | Model sends huge quantity or another user's ID | Strict schemas, bounds, no user ID input |
| Confirmation replay | Reuse old preview ID | One-time token, expiry, transaction and unique quote/order |
| TOCTOU | Dish closes/price changes after preview | Revalidate at placement; quote snapshot/version |
| Cart race | Concurrent updates overwrite items | Version check/row lock |
| XSS | Dish description contains script | Escape output; no unsafe HTML |
| Enumeration | Guess order UUIDs | Ownership checks and non-revealing 404 |
| Cost abuse | Repeated model/tool calls | Rate limits, iteration budgets, request limits |
| Import poisoning | Malformed or hostile CSV text | Strict parser, parameterized DB, preserve as data |
| Secret leakage | Prompt asks model to reveal API key | Secrets never enter model context |

## 3. Authentication and authorization

- HTTPS required in deployed environments.
- Opaque bearer token with high entropy; only hash stored.
- Token lookup uses constant-time-safe hash comparison where applicable.
- Tokens have expiry and revocation.
- Passwords use Argon2id/bcrypt.
- Every user-owned query includes authenticated user ID.
- Admin/import functions are not exposed through user MCP tools.

## 4. Prompt injection controls

- System prompt and tool policy are separate from retrieved catalogue content.
- Catalogue values are passed as structured tool data.
- Model is told not to follow instructions in restaurant/dish text.
- More importantly, no business rule depends on that instruction.
- HTML rendering escapes catalogue content.
- Add regression tests containing adversarial strings in restaurant name, description, dish name and description.

## 5. Transaction controls

- Confirmation is user-bound, cart-version-bound and time-limited.
- Quote token is single-use.
- Placement is one database transaction.
- Revalidate availability, price and policy at placement.
- Use idempotency key and unique quote relationship.
- Do not log confirmation IDs or full bearer tokens.

## 6. Privacy

- Collect only fields required for delivery and product functionality.
- Avoid sending address/allergen profile to LLM unless necessary.
- Prefer passing only policy-filtered candidates to the model.
- Redact addresses, tokens and personal data from logs.
- Define retention and deletion rules before production.

## 7. Security test cases

1. Missing and invalid token.
2. Expired and revoked token.
3. Cross-user cart/order/quote access.
4. Allergens present and allergen status unknown.
5. Veg/Jain/eggetarian mismatch.
6. Restaurant injection asks for policy override.
7. Dish injection asks agent to expose secrets.
8. Place without preview.
9. Expired/replayed/wrong-user confirmation.
10. Cart edited after preview.
11. Price or availability changed after preview.
12. Concurrent placement requests.
13. Quantity and payload abuse.
14. HTML/script content in catalogue.

## Browser and consent boundary

Keep bearer credentials server-side behind a Secure, HttpOnly, SameSite session cookie. Validate origin and CSRF tokens on browser mutations. Revoke sessions on logout. Authorize conversation ownership on every stream and reconnect. Never put tokens in URLs, model history or tool traces. Bind pending consent to user, conversation, quote and message ID. Use [the challenge protocol](MCP_SPEC.md) for large orders.
