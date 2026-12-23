# Twiggy Genie

Order from a simulated catalogue of 120 restaurants and 3,000 dishes across six cities. The Next.js chat and external MCP clients use the same authenticated commerce tools. See [architecture](ARCHITECTURE.md), [verification and limitations](FINAL_REPORT.md) and the [release checklist](IMPLEMENTATION_CHECKLIST.md).

## Run locally

Use Python 3.12, Node.js 22 and Docker Desktop. Keep the supplied dataset in the repository. From a fresh checkout in PowerShell, run

```powershell
cd backend
if (!(Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
docker compose up -d db
python -m alembic upgrade head
python -m app.import_catalogue
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal from the repository root, run `cd backend` and `.\.venv\Scripts\python.exe -m app.worker` for simulated order updates. In a third, run `cd frontend`, `npm ci` and `npm run dev`. Open [Genie](http://localhost:3000) and [API readiness](http://127.0.0.1:8000/health/ready).

For live classification, set `LLM_PROVIDER=gemini` and `LLM_API_KEY` in the private backend `.env` and restart the API. For offline classification use `LLM_PROVIDER=local`. Never commit keys or bearer tokens.

## Swap a dish or recall a favourite

With several items in the cart, try “Swap the paneer for something less spicy.” If two dishes match, choose the original by name or number. Select a replacement with **Swap** or say “the first one”. Genie keeps the quantity and the other cart lines. If the cart changed while you were choosing, ask again to get fresh options.

Try **My usual**, “My usual from Chaat Hub 1” or “Same as last time”. Genie ranks dishes from your own non-cancelled orders in the current city by order count, then recency. The last-time request uses the most recent matching order. Genie checks live menu eligibility and the remaining budget before suggesting up to two dishes. Select a dish to add one serving. Checkout still requires a fresh preview and explicit confirmation.

## Follow a delivery in Genie

Run the order worker alongside the API. Place a simulated order in chat, or return to Genie after checkout. A status strip above the conversation shows the restaurant, order number and progress. Open the strip for order details. The simulator normally advances every 15 seconds. You can keep typing or speaking while the order updates.

Genie subscribes to the three newest active orders in its loaded order list. Open Orders for the complete history. If an order was placed in another client, refresh the order list to discover it. Delivery and cancellation end their streams. The completed card can be dismissed. See [the SSE contract](backend/README.md#order-status-stream).

## Meal suggestions

Ask “What should I eat now?” or select the chat shortcut. Genie uses India local time to suggest breakfast, lunch, an evening snack or dinner. Suggestions come from the current catalogue and respect the customer's preferences. Weather is not used.

## Speak to Genie

Tap the mic in chat once. Hinglish is selected by default. To use Indian English, switch languages in the chat bar. Chrome may ask for microphone permission and may process speech using its speech service. Twiggy receives the final transcript automatically when you finish a phrase. Partial words stay in the composer.

Try “Mujhe teen sau rupaye ke andar teekha veg dikhao”, then “Pehla wala add kar do”. Genie pauses listening during playback and resumes after its reply. Some spoken prompts are in Hindi and others retain English wording. At checkout or another approval step, voice stops so you can review the action and respond in chat. Tap **Stop** to end voice mode. Stopping does not undo a message already sent. Changing tabs, starting a new chat or leaving chat also ends the session. Use Chrome on localhost or HTTPS. Device voice availability varies.

## Test the MCP server

Enable `ENABLE_EVAL_ENDPOINT=true` in the backend environment for controlled evaluation and restart the API. Each request creates an isolated test user. Disable this endpoint outside evaluation.

```powershell
$profile = '{"diet":"veg","allergens":["peanut"],"city":"Mumbai","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/eval/token -ContentType application/json -Body $profile
npx --yes @modelcontextprotocol/inspector
```

In Inspector select Streamable HTTP and connect to `http://127.0.0.1:8000/mcp`. Set the Authorization header to `Bearer <token>` using the value of `$session.token`. List tools and try `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart` and `preview_order`. After user approval, pass the preview's confirmation ID to `place_order`. Use `track_order` and `cancel_order` with the resulting order ID. See [backend instructions](backend/README.md) for the automated Inspector and SDK checks.

## Evaluation

From the activated backend environment run `python -m pytest -q tests` and `python evaluate_genie.py --provider local`. For a paid live run use `python evaluate_genie.py --provider gemini` with a configured key. Each evaluation uses isolated simulated accounts. In the frontend folder run `npm run typecheck`, `npm run build` and `npm test` with Chrome installed and the API running.

| 40 supplied intents | Success | Observed violations | Mean tool calls | Mean / p95 latency | Estimated model cost |
|---|---:|---:|---:|---:|---:|
| [Local with swaps and memory](backend/reports/local-20261223-130353.json) | 34/40 (85%) | 0 | 2.975 | 929 / 2,359 ms | $0 |
| [Local with time-based suggestions](backend/reports/local-20261223-142040.json) | 34/40 (85%) | 0 | 2.975 | 595 / 1,517 ms | $0 |
| [Earlier Gemini after retries](backend/reports/gemini-20261223-091912.json) | 34/40 (85%) | 0 | 2.975 | 3,907 / 8,295 ms | $0.000927 |

The [first Gemini run](backend/reports/gemini-20261223-090722.json) passed 28/40 with seven missing model responses. [Retrying missing responses](backend/reports/gemini-20261223-091014.json) left one missing, then retrying case 38 completed coverage. Combined latency and cost count retained attempts only. The estimate uses 1,385 input and 387 output tokens at $0.25 and $1.50 per million respectively, excluding free-tier adjustments and discarded attempts. The Gemini benchmark predates the allergy fix.

## Deploy to Render

The root [Render Blueprint](render.yaml) defines the Next.js web service, FastAPI/MCP API and PostgreSQL database in Singapore. The API runs order transitions in its process while awake, so a separate paid worker is not required. The frontend calls the API's public HTTPS URL through its server-side proxy. API startup applies Alembic migrations and imports the bundled dataset; later imports of the same dataset are skipped. `LLM_API_KEY` is requested as a Render secret and is never stored in this repository. Evaluation-token creation stays disabled.

Connect this GitHub repository to Render, create a Blueprint from `render.yaml`, set the requested Gemini key in Render and deploy on the free plans. Free web services sleep after 15 minutes without inbound traffic and can take about a minute to wake. The API-hosted order simulator pauses while the API sleeps, then catches up due transitions after it wakes. Render shares 750 free instance hours per workspace each month, so the frontend and API's active time counts against that shared allowance. Free PostgreSQL is limited to 1 GB and expires after 30 days; it has no backups. Export the data or upgrade it before expiry if it must persist. Deployed URLs and remote health/MCP/order-flow checks remain pending until the Blueprint is created in an authenticated Render workspace. See Render's [free plan limits](https://render.com/docs/free).
