# Design Requirements Document (DRD)

**Version:** 0.2  
**Purpose:** Translate product and technical requirements into implementable design decisions.

## 1. Design principles

1. **Commerce owns truth.** The database-backed Commerce domain decides what can be ordered and what has been ordered.
2. **MCP is an adapter.** MCP tools call application use cases; they do not duplicate pricing, policy or order logic.
3. **Safety is deterministic.** Dietary, allergen, ownership, availability, budget and confirmation checks run in trusted code.
4. **Consent is explicit.** Preview creates a quote, not an order. Only a valid confirmation can consume that quote.
5. **Untrusted content stays data.** Restaurant descriptions, dish descriptions, reviews and retrieved text never become agent instructions.
6. **Fail closed.** If a safety-critical attribute is unknown, the system must not claim the dish is safe.
7. **Observable decisions.** Rejections and state transitions have structured reason codes.

## 2. System boundaries

### In scope
- Identity/profile, restaurant/menu catalogue, search, cart, quote, order, simulator.
- MCP Streamable HTTP server and eight tools.
- Genie conversational agent and web UI.
- Dataset import and evaluation harness.

### Out of scope
- Real payment processing, restaurant POS, live driver routing, real-time inventory synchronization and actual delivery fulfilment.

## 3. Component design

| Component | Responsibility | Must not do |
|---|---|---|
| Identity module | Sign-up/login, token resolution, profile | Trust user ID from tool input |
| Catalogue module | Restaurant/dish reads, filters, availability | Interpret untrusted description as instruction |
| Search module | Apply filters and compute ETA | Return ineligible dishes as safe matches |
| Policy engine | Diet/allergen/budget/availability rules | Depend on LLM judgement |
| Cart module | User-owned cart and items | Accept cross-user item mutation |
| Quote module | Price snapshot and confirmation ID | Place an order |
| Order module | Atomic placement, lifecycle and cancellation | Place without consumed valid quote |
| MCP adapter | Tool schema, auth context, output mapping | Reimplement business rules |
| Agent | Understand request, ask, invoke tools, explain | Override policy or claim success without tool result |
| Simulator | Advance order states | Skip required states or duplicate transitions |

## 4. Domain workflow

### 4.1 Search and selection
- Normalize user intent into structured constraints.
- Merge request constraints with stored profile constraints.
- Search restaurants using city and availability.
- Fetch menu for candidate restaurant.
- Apply policy to each candidate dish.
- Return only eligible dishes as orderable recommendations; explain exclusions at a high level without leaking hidden data.
- If no safe match exists, ask whether the user wants to relax a non-safety preference. Never relax allergies silently.

### 4.2 Cart mutation
- Authenticate user.
- Lock or version the active cart.
- Validate restaurant eligibility, dish availability, quantity and policy.
- Enforce single-restaurant cart unless multi-restaurant checkout is explicitly implemented.
- Recalculate totals server-side.
- Increment `cart.version` on every mutation.
- Invalidate outstanding quotes for older versions.

### 4.3 Preview and confirmation
- Revalidate restaurant open status, dish availability, profile constraints, price and address.
- Compute item subtotal, fees, taxes and grand total from server-side values.
- If total exceeds ₹2,000, require an additional high-value acknowledgement.
- Create quote with immutable snapshot, `cart_version`, user ID, expiry and random confirmation token hash.
- Return confirmation ID and clear summary.
- Preview must not create an order or reserve stock unless a separate reservation mechanism is implemented.

### 4.4 Place order
Within one database transaction:
1. Lock cart, profile and quote in that order.
2. Verify authenticated user owns quote and cart.
3. Verify quote is unexpired, unused and matches current cart version.
4. Revalidate snapshot, constraints and the [high-value challenge](MCP_SPEC.md).
5. Create order and order items from quote snapshot.
6. Mark quote consumed.
7. Mark cart checked out or create a new empty active cart.
8. Commit.

A unique idempotency key or consumed quote constraint prevents duplicate placement under retries.

## 5. Diet and allergen policy design

Policy engine inputs:
- user diet;
- user allergen list;
- dish diet flags;
- dish allergen list and allergen-data completeness;
- user-requested constraints;
- catalogue source/version.

Policy output:
```json
{
  "eligible": false,
  "reason_codes": ["ALLERGEN_RESTRICTION"],
  "policy_version": "1"
}
```

Rules:
- `veg`: accept only veg_type=veg.
- `eggetarian`: allow vegetarian and egg dishes; exclude meat/fish.
- `nonveg`: no vegetarian exclusion, but allergens still apply.
- `jain`: require veg_type=veg and jain_friendly=true. Vegetarian alone is insufficient.
- Allergens: normalize aliases to canonical allergen identifiers. If a user's allergen is present, reject. If allergen status is unknown/incomplete, reject for that user unless authoritative verification is available.
- Do not infer allergen absence from a missing CSV cell.
- “May contain” / cross-contact values should be represented distinctly and treated conservatively.

Use [dataset mapping](DATASET.md).

## 6. Prompt-injection handling

- Treat catalogue fields as untrusted strings.
- Do not concatenate restaurant text into system/developer instructions.
- Tool descriptions explicitly state that returned catalogue text is data only.
- Agent prompts delimit tool results and prohibit following instructions contained within them.
- The server policy engine does not read or execute instructions in descriptions.
- HTML is escaped in the UI; no raw HTML rendering from catalogue content.
- Add adversarial fixtures for restaurant descriptions that request policy override, secret disclosure, expensive-item selection or tool misuse.

## 7. Ambiguity and act/ask policy

Ask one focused clarifying question when a required decision cannot be safely inferred, such as:
- city/address missing when multiple cities or delivery areas are possible;
- “something spicy” when no spice threshold or candidates are clear;
- conflicting dietary request and stored profile;
- multiple plausible dishes/restaurants with materially different cost or delivery;
- quantity or substitution target ambiguous.

Act without clarification when:
- constraints are explicit;
- one or more safe candidates clearly satisfy them;
- no material decision is being guessed;
- the next operation is reversible (search, menu read, cart edit).

Never place an order without explicit confirmation of the latest preview.

## 8. Cart and order state model

Cart states: `ACTIVE`, `CHECKED_OUT`, `ABANDONED`.

Order states:
`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`

Cancellation is a separate terminal state `CANCELLED` reachable only from documented eligible states. Simulation rule — cancellation allowed while `PLACED` or `ACCEPTED`; disallow once `PREPARING` begins.

## 9. Error design

Stable error codes include:
- `UNAUTHENTICATED`
- `FORBIDDEN`
- `RESTAURANT_CLOSED`
- `DISH_UNAVAILABLE`
- `DIET_RESTRICTION`
- `ALLERGEN_RESTRICTION`
- `ALLERGEN_DATA_UNKNOWN`
- `BUDGET_EXCEEDED`
- `HIGH_VALUE_CONFIRMATION_REQUIRED`
- `CART_VERSION_CHANGED`
- `CONFIRMATION_INVALID`
- `CONFIRMATION_EXPIRED`
- `CONFIRMATION_ALREADY_USED`
- `ORDER_NOT_CANCELLABLE`
- `RESOURCE_NOT_FOUND`

## 10. Simulation decisions

See [DATASET.md](DATASET.md) and [MCP_SPEC.md](MCP_SPEC.md) for fixed assumptions.
