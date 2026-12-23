# Twiggy Genie implementation checklist

- [x] Verified the reported Mumbai price-range and onion/chilli conversation. All 31 backend tests and the production build passed. The Chrome regression passed on rerun after an initial timeout. The menu lacks onion and chilli allergen data, so Genie pauses recommendations and checkout for that conversation.

This is the working status for the current project. Keep this checklist current: mark an item `[x]` only after its stated evidence is verified, and add a short note or command when completing it.

## Completed

- [x] Frontend scaffold created in `frontend/` with Next.js, TypeScript, and mock data.
- [x] Main Genie chat, discovery, cart, orders, profile, address, sign-in, sign-up, and supporting flows implemented with mock state.
- [x] Navy and saffron visual system applied across the frontend.
- [x] Responsive layout rules added for phone, tablet, and desktop widths.
- [x] Centered card styling added for account and commerce screens and visually accepted by the user. Source is in `frontend/app/responsive.css`.
- [x] Frontend preview confirmed running and visually matching the user's expectation.
- [x] Frontend TypeScript check passes: `cd frontend; npm run typecheck`.
- [x] Dataset integrity check passes: `python scripts/check_dataset.py` (120 restaurants, 3,000 dishes, 40 intents, CSV/JSON parity).
- [x] MCP contract check passes: `node scripts/check_contracts.mjs` (all eight input/output schema pairs).
- [x] Documentation pack contains product, architecture, API, data, guardrail, security, evaluation, and deployment specifications.

## Remaining work

### 1. Finish frontend presentation and verification

- [x] Verified sign-in, sign-up, orders, cart, profile and address centering and spacing in Chrome. The screen suite checked 24 states at 13 sizes from 320×568 through 1920×1080.
- [x] All 8 live Chrome tests passed with `npm test -- --workers=2` using a dedicated production server on port 3012.
- [x] Passed `npm run typecheck` and `npm run build` with the Next.js API route on Windows.
- [x] Removed the frontend mock module, seeded session, sample transcript, fabricated orders and demo reset. Test accounts are created only in browser tests.

### 2. Implement backend foundation

- [x] Start the documented Python/FastAPI backend independently in `backend/`; leave the empty root Node manifest untouched while the service is established.
- [x] Add backend dependency wiring, environment example, PostgreSQL Compose service, SQLAlchemy models and initial Alembic identity migration.
- [x] Implement liveness/readiness routes, consistent validation/API error shape, evaluation-token creation, bearer validation, profile read and logout.
- [x] Start the isolated PostgreSQL service on host port `5433` and apply the identity migration; kept the existing service on `5432` untouched.
- [x] Start the FastAPI service on `127.0.0.1:8000`; `/health/ready` returned `{ "status": "ok", "database": "ok" }`.
- [x] Verified evaluation mode on/off, isolated users, authenticated profile reads, expired tokens and logout against PostgreSQL with `test_evaluation`.
- [x] Implemented signup with Argon2id and case-insensitive duplicate email handling, login and authenticated partial profile updates. Verified persistence across sessions, isolation, input validation and revocation with `python -m pytest -q tests/test_identity.py` in `backend/` (2 passed). Restarted the API and confirmed OpenAPI routes and database readiness.
- [x] Applied `0002_catalogue` and imported 120 restaurants and 3,000 dishes with zero rejects. Verified every dish price, spice level and restaurant link, malformed input rejection and stable IDs after reimport in `test_import`.

### 3. Build commerce and safety rules

- [x] Implemented and verified authenticated restaurant search and menus, filters, pagination, prices, ETA and eligibility across six cities. Backend `python -m pytest -q tests` passed all four tests. Live HTTP search and R001 menu returned matching results on port 8000.
- [x] Applied migration `0003_cart` and verified all five live cart routes on port 8000. Confirmed quantity changes, replacement, line removal, clearing and current catalogue pricing.
- [x] Verified cart ownership, single restaurant, city, diet, allergens, availability, spice, ETA, saved budget and hard request caps. Backend `python -m pytest -q tests` passed 8 tests. Two simultaneous HTTP edits at version 0 produced one 200 and one 409 `CART_VERSION_CHANGED`.
- [x] Rechecked cart policy and totals at preview and placement. Verified exact budget approval, profile and cart invalidation, changed prices and availability, and a second challenge above ₹2,000.
- [x] Applied `0004_orders`. Verified five-minute single-use previews, expiry, owner isolation, replay rejection and idempotent receipts. Two simultaneous live placement requests returned 201 and 409 with one persisted order.
- [x] Verified lookup, tracking, cancellation and the separate `python -m app.worker` simulator. Live HTTP timeline was PLACED → ACCEPTED → CANCELLED. Tests covered delivery and cancellation refusal at PREPARING. All 13 backend tests passed with `python -m pytest -q tests`.
- [x] Added coverage for cross-user access, stale quotes, races, the exact ₹2,000 confirmation boundary and all eight hostile catalogue fixtures. Full suite result is recorded below.

### 4. Expose MCP and connect Genie

- [x] Implemented authenticated Streamable HTTP at `/mcp` with all eight commerce tools. Verified bearer expiry and revocation, origin checks, argument validation, cart safety, expired quotes and high-value confirmation. All 15 backend tests passed with `python -m pytest -q tests`.
- [x] Verified the live server with `python verify_mcp.py` in `backend/`. MCP Inspector CLI and the independent JavaScript SDK passed discovery, valid and invalid calls, reconnect and cross-user isolation. The SDK checked all eight schema pairs and exercised preview, placement, replay protection, tracking and cancellation. Root `node scripts/check_contracts.mjs` passed.
- [x] Connected the existing screens to FastAPI and PostgreSQL through typed requests and an HTTP-only session cookie. Verified signup, login, logout, address, preferences, city menus, cart edits and atomic restaurant switches, budget approval, both confirmation paths, order history, tracking, cancellation and reorder. All 16 backend tests passed. Chrome also verified stale cart recovery, session loss and cross-origin rejection.
- [x] Implemented LangGraph Genie with authenticated Gemini `gemini-3.1-flash-lite`, a local fallback, SSE chat and safe confirmation. Verified one live Gemini Chrome flow and token usage. Gemini API key stays in ignored `backend/.env`.
- [x] Kept business rules and consent in trusted server code. Verified separate budget, placement, high-value and cancellation approvals, stale previews, lost confirmation cache, unrelated replies, cross-account access and untrusted model output. Backend `python -m pytest -q tests` passed 20 tests. Frontend typecheck, production build and all 9 Chrome tests passed, including the chat checkout flow and 24 screen states at 13 sizes. MCP Inspector and the independent JS SDK passed again.

### 5. Evaluate, deploy, and document

- [x] Evaluated all 40 intents. The post-fix local run passed 34/40 with zero observed constraint violations, 2.975 calls per case, 607 ms mean latency and no model cost. The earlier Gemini run passed 34/40 after retries. See [results and pricing](README.md#evaluation).
- [x] Replayed the exact two-message allergy conversation in Chrome and through the backend. Verified strict pricing, retained dessert context, an unchanged cart and saved allergy protection. All 24 backend tests passed. See the [final report](FINAL_REPORT.md).
- [x] All 10 Chrome tests passed against the local API, including responsive layouts, allergy follow-up and order lifecycle checks.
- [x] Added inline Hinglish and English voice chat, automatic submission, spoken replies, hands-free follow-ups and local classification on Gemini errors. Verified Hindi and Roman-script inputs, budget and allergy handling, and approval boundaries. All 26 backend tests passed. Chrome voice automation simulated the speech APIs.
- [x] Typecheck, production build and all 12 Chrome tests passed across runs after updating budget approval tests for the inline buttons. Verified the voice bar at 13 viewport sizes and HTTP 200 from the frontend and API readiness endpoint.
- [x] Tested voice on the laptop’s Realtek microphone and speakers in Chrome. The user confirmed clear audio and automatic listening. Fixed a misrecognized ₹500 follow-up and the switch from desserts to spicy dishes. All 27 backend tests passed, including a replay of the three captured turns.
- [x] User confirmed the post-fix laptop retest. The production build and all three automated Chrome voice tests passed.
- [x] Created the public GitHub repository `Raj-Kharwar-26/twiggy-genie` and pushed the 153-file initial commit to `main`.
- [ ] Verify setup from a fresh clone.
- [x] Added GitHub Actions checks for MCP schemas, frontend build/typecheck and PostgreSQL-backed backend tests. Local secret setup, Alembic, dataset import, Gemini configuration and evaluation steps are documented in `backend/README.md`.
- [x] Prepared the free Render Blueprint, API and frontend container definitions, HTTPS service URL wiring, Gemini secret prompt, startup migrations, idempotent dataset import and in-process order simulator. TypeScript, frontend production build, YAML parsing and initial API container build passed locally. Docker Desktop disconnected during the frontend image build after `npm ci`.
- [ ] Create and deploy the free Render Blueprint after signing into the Render workspace. Free web services sleep after 15 minutes; the free PostgreSQL database expires after 30 days and has no backups.
- [ ] Verify deployed health, auth isolation, MCP discovery, safe order flow, and cancellation.
- [ ] Update architecture, walkthrough, deployment and evaluation pack documents with deployed URLs and remote verification evidence.

## Brief review and remaining verification

- [x] Swap and preference memory release checks passed. All 29 backend tests, 14 Chrome tests, TypeScript, production build and eight MCP schema pairs passed locally.

- [x] Rechecked all eight MCP input and output schema pairs with `node scripts/check_contracts.mjs`. The input, error and cart operation checks passed.
- [x] M4 — Verified “swap the paneer for something less spicy” with multiple items through MCP and Chrome. Backend tests cover ambiguous source selection, retained quantities, untouched unrelated lines, unavailable alternatives and stale cart rejection.
- [x] M6 — Reran the [40 local intents](backend/reports/local-20261223-130353.json) after the swap and memory update. 34 passed with zero observed constraint violations. Updated README metrics. The earlier Gemini results are historical.
- [ ] From outside the deployment, use `POST /api/eval/token` with the supplied profile format and use that bearer token at `/mcp`. Enable the evaluation endpoint on the judging instance. Verify two fresh users, expired and replayed confirmations, and all eight tools.
- [ ] Rehearse the walkthrough covering server-owned confirmation IDs, clarification versus action and a measured evaluation failure with the change it prompted.

### Optional improvements from the brief

- [x] G2 — Verified “My usual” after reloading Chrome. Backend tests cover restaurant filtering, frequency, recency, cancelled orders, changed allergy settings, budget limits and isolation between accounts. Suggestions require selection and never place an order.
- [x] G3 — Live SSE tracking stays visible in Genie chat and on the order-status screen. A browser check verified the status strip appears after reload and remains visible on order details while its status updates from PLACED to ACCEPTED over SSE. Existing coverage verifies all five simulator stages, a preserved draft, cancellation, terminal cursor handling and logout.
- [x] Bonus — Implement shared group rooms, invite links, participant list, dish suggestions from the live eligible menu, host review and cart acceptance through existing cart policy checks.
- [x] Applied Alembic migration `0006_groups` to the local PostgreSQL database.
- [x] Verified with two isolated Chrome sessions: guest joined by invite link, suggested Mysore Masala Dosa, host accepted it into the host cart, and the guest cart stayed empty.
- [x] Bonus — Added time-of-day meal suggestions using India local time. Genie searches available breakfast, lunch, snack or dinner dishes using current preferences. The backend suite passed 34 tests. Weather integration remains unimplemented.

## Current blockers / risks to resolve

- The development frontend returned HTTP 200 on port 3000. Backend readiness and PostgreSQL passed on port 8000. Keep the worker running for simulated order updates.
- Render free hosting has been selected and its configuration is prepared. Live provisioning is pending Render account access. Free database durability and web service sleep limits apply; the application remains local until then.
- [Final report](FINAL_REPORT.md) lists six unsuccessful cases and links to the raw results. Delivery estimates use city-centre coordinates. Shared-link group ordering passed a two-account local browser check. Voice input requires browser speech recognition.

