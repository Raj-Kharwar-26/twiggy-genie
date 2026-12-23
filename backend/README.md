# Twiggy Genie backend

FastAPI service using PostgreSQL, SQLAlchemy and Alembic. It starts with liveness/readiness checks, isolated evaluation identities, hashed expiring bearer tokens, profile reads and logout. The evaluation token endpoint is disabled unless `ENABLE_EVAL_ENDPOINT=true` is explicitly configured.

## Local development

Requirements: Python 3.12+ and Docker Desktop with its engine running.

```powershell
cd D:\openIndiaAi\backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
docker compose up -d db
python -m alembic upgrade head
python -m uvicorn app.main:app --reload
```

The API listens at `http://127.0.0.1:8000`; PostgreSQL is mapped to host port `5433` to avoid colliding with other local projects. Open `/docs` for the generated API reference. `GET /health/live` does not depend on PostgreSQL; `GET /health/ready` checks the database. Set `ENABLE_EVAL_ENDPOINT=false` outside controlled evaluation runs.

## Implemented routes

- `GET /health/live`
- `GET /health/ready`
- `POST /api/eval/token` (evaluation flag required)
- `POST /api/auth/signup` (201)
- `POST /api/auth/login` (200)
- `GET /api/me`
- `PATCH /api/me/profile`
- `POST /api/auth/logout`

Signup accepts this example payload. Login takes only the email and password. Both return `token` and `expires_at`. Email matching ignores case. Passwords use Argon2id and must be 8–256 characters at signup.

```json
{
  "email": "demo@example.com",
  "password": "sample-only-password",
  "profile": {
    "display_name": "Raj", "address": "Sample Street", "city": "Mumbai",
    "latitude": 19.1, "longitude": 72.9, "diet": "veg", "allergens": [], "budget": 500
  }
}
```

Use `Authorization: Bearer <token>` for profile reads, edits and logout. PATCH accepts changed profile fields directly, for example `{"budget":375.25}`. Budget input is in rupees. The returned profile includes `default_budget_paise` and a version that increments on changes. Checkout must compare this version with the preview before placing an order. Logout revokes the current token.

The evaluator endpoint creates a fresh user per request and returns only `token`. Only token digests are stored. For local evaluation set `$env:ENABLE_EVAL_ENDPOINT = "true"` before launching Uvicorn.

## Restaurant catalogue

Run these commands from the backend folder with PostgreSQL running. The importer reads the original extracted v1 folder in the project root. Use `--source PATH` to select another copy.

```powershell
python -m alembic upgrade head
python -m app.import_catalogue --dry-run
python -m app.import_catalogue
```

The importer validates all 120 restaurants and 3,000 dishes before writing. Invalid rows are reported on stderr. Each successful run records a batch and updates rows by source ID in one transaction. It preserves internal IDs and existing dish availability. The 40 intents stay separate for evaluation.

Both routes require the same bearer token as the profile endpoint.

- `GET /api/restaurants?query=dosa&veg_only=true&max_price=350&limit=10` searches restaurant names, cuisines and dish names. Optional filters include `city`, `cuisine`, `min_rating`, `max_eta_minutes` and `open_now`. Search defaults to open venues in the profile city. Pass `open_now=false` to include closed venues. Repeat the same filters with `cursor` set to the returned `next_cursor` for another page. The maximum page size is 50.
- `GET /api/restaurants/R001/menu` lists every dish with price in paise, eligibility, reasons and estimated minutes. Search returns the fastest matching dish at each venue, ordered by restaurant rating then ID. A closed venue can be browsed but its dishes are ineligible. Travel estimates use the stored location or the profile city's mean restaurant coordinates for evaluation users.

## Cart

Use a bearer token for all five routes. Each successful edit returns the current cart with integer paise totals. Fees and taxes are zero in this simulation. A new cart starts at version 0. Send the last returned `cart_version` as `expected_version` in POST bodies or as a query parameter for PATCH and DELETE. On a 409 `CART_VERSION_CHANGED`, fetch the cart again before editing.

| Request | Behavior |
| --- | --- |
| GET /api/cart | Read the current user's cart at current catalogue prices |
| POST /api/cart/items | Add, set, remove or replace a dish |
| PATCH /api/cart/items/D0001 | Set the absolute quantity with `{"quantity":2}` |
| DELETE /api/cart/items/D0001 | Remove one dish |
| DELETE /api/cart | Clear items and constraints while advancing the version |

Item paths use the returned dish ID. POST defaults to adding one. Quantities must be integers from 1 to 99. A replacement keeps the old quantity unless supplied. For example, after adding D0001, send the following body to swap it for D0005.

```json
{"operation":"replace","replace_dish_id":"D0001","dish_id":"D0005","expected_version":1}
```

POST accepts optional `constraints` with `diet`, `allergens`, `budget` in rupees, `min_spice`, `max_spice` and `max_eta_minutes`. Limits can tighten until the cart is cleared. Each edit checks the resulting dishes against the profile and the saved limits. The longest preparation time plus travel determines whether the cart meets the ETA cap.

Over-budget edits return 422 with the proposed totals and leave the cart unchanged. When `error.details.can_stage` is true, an explicit retry with `X-Stage-Over-Budget: true` on POST or PATCH can stage the items above the profile default for review. This never overrides a request budget, changes the profile or grants checkout approval.

## Simulated orders

Run `python -m alembic upgrade head` before starting the API. In a separate terminal in the backend folder, activate the same environment and run `python -m app.worker`. The worker advances due orders every 15 seconds through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. It resumes overdue transitions after a restart. Tracking reads do not advance orders.

1. Send `POST /api/orders/preview` with `{}`. If the saved budget is exceeded, ask for approval of the exact itemized total before retrying with `{"approved_total_paise":68600}` for a ₹686 order. A hard request limit always applies. Delivery addresses must fit the 256-character preview contract.
2. Display the restaurant, items, total, destination and ETA. After explicit confirmation, send `POST /api/orders` with `confirmation_id` from the latest preview and an optional unique `idempotency_key`. Confirmations expire after five minutes. New previews and cart or profile edits invalidate earlier confirmations.
3. Above ₹2,000, the first placement returns HTTP 409 with `HIGH_VALUE_CONFIRMATION_REQUIRED`. Show the total again and wait for a second confirmation. Send the original `confirmation_id` plus `error.details.challenge_id` as `challenge_id` and use a fresh idempotency key. Keep both secrets out of logs and chat history. The client collects consent. The server checks the protocol and revalidates the order.
4. Successful placement returns HTTP 201. Retry an identical successful request with its original key to receive the original receipt. Use `GET /api/orders/{order_id}` or `GET /api/orders/{order_id}/track` for the current timeline.
5. Send `POST /api/orders/{order_id}/cancel` with an optional `reason` in the JSON body while PLACED or ACCEPTED. Later attempts return HTTP 409.

## Authenticated MCP

The FastAPI process also serves Streamable HTTP at `http://127.0.0.1:8000/mcp`.
Configure a client with the bearer token from signup or login in the
`Authorization: Bearer <token>` header on every request, including initialization
and discovery. The server is stateless. Browser origins must appear in
`CORS_ORIGINS`. Use HTTPS outside local development.

The server reads [tools.json](../Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/tools.json)
at startup. Include it at that relative location when packaging the service.
Use `search_restaurants` and `get_menu` for discovery. Pass any extra search
constraints again to `add_to_cart` to enforce them on the cart. Use the
`cart_version` from `view_cart` as `expected_version` for edits.

Use `preview_order`, `place_order`, `track_order` and `cancel_order` for the
simulated order flow above. The client must obtain explicit consent at each
confirmation step. Inspect `structuredContent` for the complete result and
`isError` for business failures. Missing, expired or revoked tokens return HTTP 401.
MCP edits reject amounts above the saved budget. Explicit over-budget staging
is available through the REST cart header described above.

## Genie chat

Apply Alembic revision `0005_genie` and run the same API process as MCP.
The default `LLM_PROVIDER=auto` selects Gemini when a backend `LLM_API_KEY`
is present and the local nearest-neighbour intent classifier otherwise. For
an explicit choice set `LLM_PROVIDER=gemini` or `LLM_PROVIDER=local` in the
ignored backend `.env`. The default model is `gemini-3.1-flash-lite`. Restart
the API after changing configuration. Never put a key in frontend settings.
Gemini classifies open-ended requests. This sends the current
utterance to the configured provider. The runtime does not append the account,
menu, order credentials or history to the model input. A provider outage returns
`AGENT_UNAVAILABLE`. The commerce UI and MCP endpoint remain independent.

Send an authenticated `POST /api/chat` with a fresh UUID `message_id` and
`text`. Read the SSE `conversation` event and include its `conversation_id`
on subsequent turns. Reuse the same message ID and text for a network retry.
The server replays completed receipts and rejects conflicting or concurrent
messages. Use a new conversation to start over. The web client keeps the current
conversation ID in memory and starts fresh on reload.

LangGraph separates interpretation from execution. The agent uses the MCP
SDK over authenticated in-process Streamable HTTP. Inspect the tool names,
status and elapsed time in the meal checks. Only direct affirmative replies
to a pending question can approve a budget exception, place or cancel an order.
Staging an over-budget cart uses an explicit second turn and the
`X-Stage-Over-Budget` header. Staging grants no checkout approval.

PostgreSQL stores owner-scoped checkpoints and event receipts. Treat these as
private order data, including preview destinations. Confirmation IDs and
challenge IDs stay in a process-local cache bound to the user, login and
conversation. Use one API worker locally. After a restart, expiry or cache
miss, request a new preview. Before scaling to multiple replicas, replace this
cache with shared protected storage or configure sticky routing.

## Reproduce the 40-intent evaluation

Run `python evaluate_genie.py --provider gemini` from the backend directory
with the catalogue imported, the database migrated and a working Gemini key.
This sends synthetic messages to Gemini and can incur charges. Use
`--provider local` for a separate offline baseline. Evaluation tokens are
enabled inside the test process only. Each case uses a fresh user and removes
its simulated data on completion. Reports under `reports/` include dataset
hashes, tool outcomes, model metadata, latency, observed safety failures and
the standard text price estimate for the configured Flash-Lite model.

For a complete report with missing model responses, append
`--retry-missing reports/<original-file>.json`. This writes a new combined
report, preserves the original and lists retried IDs. Retry latency replaces
the earlier attempt for those rows. The combined report is not a clean first
run. The evaluator exits unsuccessfully if model coverage is incomplete.

## Order status stream

Use an authenticated `GET /api/orders/{order_id}/events` with `Authorization: Bearer <token>`. The web client opens an EventSource through the Next.js proxy, which reads its HTTP-only cookie. No token goes into the URL. Missing authentication returns 401. An unknown order or an order owned by another account returns 404.

The initial `order_status` event carries the latest committed status. Each event has a numeric SSE ID. The JSON payload includes only `order_id`, `status` and `at`. On reconnect, `Last-Event-ID` resumes after that order's matching event. A cursor belonging to another order is rejected. A client already at the terminal event receives HTTP 204. The stream sends heartbeat comments while idle, closes on delivery or cancellation and emits `session_expired` if the bearer token stops being valid.

Keep response buffering off and allow persistent HTTP connections through the deployment proxy. The backend checks for committed events once per second per active stream. The independent worker advances orders. Run `python -m pytest -q tests/test_orders.py` for the cursor and ownership checks and `npm test -- tests/tracking.spec.ts` from the built frontend with the API and worker running for the browser lifecycle.

## Integration checks

With the local PostgreSQL migration applied, run these commands in the backend folder. Each test uses a transaction that rolls back. Evaluation mode is enabled only inside the relevant test.

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

For the live smoke test, start the API with the local development database,
apply all migrations and import the catalogue first. Install the root Node
dependencies and cache Inspector with `npx --yes @modelcontextprotocol/inspector --cli --help`.
Then run `python verify_mcp.py` from the backend directory. It creates two
temporary local accounts, exercises the JavaScript SDK and Inspector CLI,
and removes those accounts and their simulated orders on exit.

