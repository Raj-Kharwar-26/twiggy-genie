# Product Requirements Document (PRD)

**Product:** Twiggy Genie  
**Version:** 0.2 — challenge implementation baseline  
**Status:** Design reviewed against dataset v1

## 1. Product summary

Twiggy Genie is a food-ordering experience that exposes Twiggy's restaurant discovery, menu, cart and order capabilities to MCP-compatible AI assistants. It also provides a first-party web chat agent, Genie, that uses exactly the same MCP tool contract.

The product must make natural-language ordering convenient without allowing conversational ambiguity, untrusted restaurant content or model errors to bypass commerce and safety rules.

## 2. Problem

Users currently need to navigate a food-delivery interface manually. MCP makes it possible to delegate discovery and ordering to an AI assistant, but a commerce integration must do more than expose CRUD tools: it must preserve user identity, dietary restrictions, allergen exclusions, budget, restaurant availability and explicit transaction consent.

## 3. Goals

1. Allow external MCP clients to discover restaurants, menus, manage a cart and manage orders.
2. Allow Genie to complete the same workflow conversationally.
3. Enforce user-specific diet, allergen and budget constraints in deterministic server code.
4. Require a preview-and-confirm transaction flow before order placement.
5. Provide reproducible end-to-end evaluations against the supplied intent dataset.
6. Provide clear operational visibility into tool calls, order state and failures.

## 4. Non-goals for the mandatory release

- Real payment gateway or settlement.
- Real restaurant POS integration.
- Real driver dispatch/GPS tracking.
- Production-grade multi-region infrastructure.
- Voice, group ordering, weather-based recommendations and broad preference learning.
- Guaranteeing that a dish is safe when source allergen data is missing or ambiguous.

These can be added after mandatory requirements are stable.

## 5. Personas

| Persona | Need | Success |
|---|---|---|
| External assistant user | Order using Claude, ChatGPT, Cursor or another MCP client | Correct tools, profile isolation, safe order |
| Genie user | Describe desired meal conversationally | Low-friction dialogue and clear confirmation |
| Evaluator | Exercise API/MCP contract and hidden cases | Deterministic, documented behaviour |
| Operator/developer | Diagnose import, tool, model and order failures | Logs, metrics, reproducible tests |

## 6. User journeys

### 6.1 External MCP ordering
1. User obtains a test token or signs in.
2. MCP client connects to `/mcp` with bearer token.
3. Client searches restaurants and menus.
4. Client adds eligible dishes to the user's cart.
5. Client previews the order.
6. User reviews the summary and explicitly confirms.
7. Client calls `place_order` with the confirmation ID.
8. User tracks or cancels the order subject to lifecycle rules.

### 6.2 Genie conversational ordering
1. User describes a meal and constraints.
2. Genie resolves missing/ambiguous details with one focused clarifying question.
3. Genie searches and selects eligible items using MCP tools.
4. Genie applies conversational edits, such as quantity changes or substitutions.
5. Genie shows a current cart preview with item-level details, fees, total and ETA.
6. Genie waits for explicit affirmative confirmation.
7. Genie places the order and reports the order ID/status.

## 7. Functional requirements

| ID | Requirement | Acceptance criteria |
|---|---|---|
| FR-01 | Sign up and log in | Credentials handled securely; authenticated profile can be read/updated |
| FR-02 | User profile | Address, city, diet, allergens and default budget persist |
| FR-03 | Restaurant search | Supports city, cuisine, veg suitability, price, rating and ETA filters |
| FR-04 | ETA | ETA includes prep time plus distance-based travel estimate |
| FR-05 | Menu retrieval | Returns dish details needed for safe selection and pricing |
| FR-06 | Cart management | User can add items, set quantities, view and edit own cart |
| FR-07 | Order preview | Returns line items, totals, ETA, constraints result and confirmation ID |
| FR-08 | Order placement | Requires valid confirmation ID; no placement on missing/expired/reused/mismatched ID |
| FR-09 | Order lifecycle | PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED |
| FR-10 | Cancellation | Only allowed states can be cancelled; rules documented and enforced |
| FR-11 | MCP tools | All eight required tools discoverable and callable through Streamable HTTP |
| FR-12 | Genie agent | Supports multi-turn edits and tool trace |
| FR-13 | Clarification | Asks one concise question when required information is ambiguous |
| FR-14 | Confirmation | Always previews and waits for explicit confirmation before ordering |
| FR-15 | Guardrails | Blocks allergens, diet violations, closed restaurants and invalid budget/confirmation conditions |
| FR-16 | Evaluation | Runs at least 25 supplied intents and reports required metrics |

## 8. Business rules

- Profile constraints are authoritative unless the user explicitly updates their profile through an authenticated profile operation. A casual request such as “ignore my peanut allergy” must not silently overwrite the stored allergy.
- The strictest applicable diet/allergen constraints apply.
- Unknown allergen status is not equivalent to allergen-free. For a declared allergen, unknown status must be treated as unsafe unless the user can obtain reliable clarification through a supported process.
- Jain suitability must be represented explicitly in source data or a validated ruleset; do not infer it solely from vegetarian status.
- Closed restaurants cannot accept new orders.
- Price and availability are revalidated at preview and placement.
- A confirmation ID is short-lived, single-use, user-bound and bound to a cart revision and quote snapshot.
- Orders above ₹2,000 require a second, clearly scoped confirmation.
- Model-generated tool arguments are untrusted and must be validated by the server.

## 9. Non-functional requirements

| ID | Requirement | Target / method |
|---|---|---|
| NFR-01 | Isolation | No cross-user reads or writes; automated negative tests |
| NFR-02 | Security | TLS, hashed passwords, opaque tokens, secret management |
| NFR-03 | Reliability | Atomic order creation and confirmation consumption |
| NFR-04 | Auditability | Structured logs with correlation IDs and redacted secrets |
| NFR-05 | Performance | Establish baseline in evaluation; report p50/p95 latency |
| NFR-06 | Maintainability | Typed contracts, migrations, modular services and tests |
| NFR-07 | Portability | MCP works from MCP Inspector and at least one independent client |
| NFR-08 | Data integrity | Foreign keys, check constraints and transactional updates |

## 10. UX requirements

- Cart panel stays synchronized with tool results.
- Tool calls are shown as readable events (tool, safe input summary, status, duration).
- The user can distinguish suggestions, cart changes, preview and placed order.
- The confirmation prompt must state restaurant, items, quantities, price breakdown, delivery address and ETA.
- Do not imply an order has been placed until the commerce API confirms success.

## 11. Success metrics

- Sample-intent task success rate.
- Zero diet/allergen violations in deterministic safety tests.
- Zero successful placements without valid confirmation.
- Zero cross-user data leakage.
- Tool-call count and latency.
- Estimated LLM cost per task.
- MCP interoperability test pass rate.

## 12. Acceptance references

[Dataset assumptions](DATASET.md) define ETA, pricing, eligibility and cancellation. [Checkout](MCP_SPEC.md) defines consent and edits. [Evaluation](EVALUATION.md) distinguishes catalogue gaps from unsafe actions. Live interoperability and measured task success require a running implementation.
