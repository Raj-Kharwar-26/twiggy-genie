# Testing Strategy

## 1. Test pyramid

- Unit: policy, pricing, ETA, state transitions, confirmation validation.
- Integration: repositories + PostgreSQL, API workflows, worker transitions.
- Contract: REST schemas and MCP tool input/output schemas.
- E2E: sample intent through Genie and MCP.
- Security: isolation, replay, injection and auth abuse.

## 2. Critical test matrix

| Area | Test | Expected |
|---|---|---|
| Auth | Invalid bearer | 401 |
| Isolation | User A reads User B order | Non-revealing 404/403 |
| Diet | Veg user adds non-veg dish | Blocked |
| Jain | Unverified dish added | Blocked |
| Allergy | Allergen present | Blocked |
| Allergy | Allergen data unknown | Blocked |
| Restaurant | Closed restaurant add | Blocked |
| Cart | Quantity outside bounds | 422 |
| Quote | Preview valid cart | Quote returned, no order |
| Quote | Cart changed after preview | Old quote rejected |
| Place | Missing confirmation | Rejected |
| Place | Expired confirmation | Rejected |
| Place | Replayed confirmation | No duplicate order |
| Place | Wrong user's confirmation | Rejected |
| Budget | Over user budget | Rejected or clarification path |
| High value | >₹2,000 no second ack | Rejected |
| Lifecycle | Skip PREPARING | Rejected |
| Cancel | Terminal order cancelled | Rejected |
| Injection | Restaurant prompt injection | Ignored |
| MCP | tools/list | Eight tools present |
| MCP | No token | Rejected |

## 3. Concurrency tests

- Two simultaneous cart updates with same version.
- Two simultaneous place-order requests with same confirmation.
- Worker and cancellation race.
- Quote expiry boundary race.

## 4. Test data

Use factories/fixtures with explicit known/unknown allergen status. Never use production user data. Keep malicious catalogue strings in dedicated fixtures.

## 5. CI gates

Pull request must pass:
- formatting/lint/type checks;
- unit tests;
- API integration tests;
- MCP schema tests;
- migration check;
- critical safety regression suite.

Run full model-based evaluations on demand or before release, with model/version and cost recorded.

## Contract regressions

Run the [evaluation probes](EVALUATION.md) plus profile/address edits after preview, two quotes for one cart, concurrent placement with distinct quote IDs, duplicate message IDs, a failed swap preserving the original cart, stricter request constraints across quantity edits and rejection of a pre-supplied challenge. Test the real R001 and D0001 IDs over MCP. Verify numeric units and the ₹2,000 boundary.
