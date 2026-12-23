# Twiggy Genie

**A food-commerce platform exposed through MCP, with a first-party conversational ordering agent.**

> v0.2 design specification. [Dataset mapping](DATASET.md) and [MCP schemas](tools.json) are available. Runtime services and evaluation results remain planned.

## 1. Project goals

Twiggy Genie lets a user discover restaurants, inspect menus, build a cart and place a food order through any compatible MCP client or Twiggy's own Genie web app. Both external clients and Genie use the same authenticated MCP tools and commerce rules.

The backend—not the LLM—owns identity, profile constraints, cart ownership, pricing, restaurant availability, confirmation validity and order state.

## 2. Proposed stack

- Web: Next.js + TypeScript
- Commerce API: Python + FastAPI
- MCP: official MCP Python SDK, Streamable HTTP transport
- Agent orchestration: LangGraph behind a provider-neutral model adapter
- Database: PostgreSQL; SQLAlchemy 2.x + Alembic
- Validation: Pydantic
- Tests: pytest, HTTPX, MCP Inspector and browser E2E tests
- Deployment: Next.js on Vercel; API/MCP/worker on a container platform; managed PostgreSQL

These are initial architecture decisions, not challenge-mandated technologies.

## 3. Repository layout

```text
twiggy-genie/
├── apps/
│   └── web/                    # Genie Next.js application
├── services/
│   ├── commerce/               # FastAPI commerce API
│   ├── mcp/                    # Streamable HTTP MCP server
│   ├── agent/                  # Genie orchestration and policy adapter
│   └── worker/                 # Order lifecycle simulator
├── packages/
│   ├── contracts/              # Shared schemas and generated types
│   └── policy/                 # Deterministic safety/policy functions
├── data/
│   ├── raw/                    # Original challenge data; do not edit
│   └── processed/              # Normalized import artifacts
├── scripts/
│   ├── import_dataset.py
│   ├── create_eval_token.py
│   └── run_evals.py
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── mcp/
│   └── e2e/
├── docs/                       # This documentation package
├── docker-compose.yml
├── .env.example
└── README.md
```

## 4. Local setup (target workflow)

1. Install Python 3.12+, Node.js LTS, Docker and Docker Compose.
2. Copy `.env.example` to `.env` and set secrets.
3. Start PostgreSQL with `docker compose up -d db`.
4. Install backend dependencies and run Alembic migrations.
5. Run `python scripts/check_dataset.py` from the repository root.
6. Run the dataset importer in dry-run mode, inspect rejects, then import.
7. Start Commerce API, MCP server, worker and web app.
8. Run unit, integration and MCP tests before opening the app.

Exact commands should be added when the repository scaffold and dependency files are created.

## 5. Required evaluation token

The evaluator contract is:

`POST /api/eval/token`

Request:
```json
{
  "diet": "veg",
  "allergens": ["peanut"],
  "city": "Mumbai",
  "budget": 500
}
```

Allowed diet values: `veg`, `jain`, `eggetarian`, `nonveg`.

Response:
```json
{ "token": "<opaque-bearer-token>" }
```

The endpoint creates a fresh isolated user and profile for every valid request. It is an evaluation-only endpoint: disabled in production unless explicitly enabled in a controlled evaluation environment. The returned token is used as `Authorization: Bearer <token>` for `/mcp` and authenticated API requests.

## 6. MCP connection

- Endpoint: `https://<host>/mcp`
- Transport: MCP Streamable HTTP
- Authentication: `Authorization: Bearer <token>`
- Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

For local MCP Inspector testing, create a test user/token, configure the Streamable HTTP endpoint and pass the bearer token in request headers. Confirm tool discovery and execute a read-only search before testing cart/order operations.

## 7. Safety guarantees

- User profile constraints are enforced in server-side policy code.
- Every cart, confirmation and order is scoped to the authenticated user.
- `place_order` requires a valid, unexpired, unused confirmation ID bound to the user and the exact cart revision.
- Confirmation is consumed atomically with order creation.
- Restaurant/menu text is untrusted data and cannot change system policy.
- A user must explicitly confirm the displayed order summary before placement.
- Orders above ₹2,000 require an additional explicit confirmation.

## 8. Dataset and contracts

See [dataset validation](DATASET.md), [checkout](MCP_SPEC.md), [architecture](../../ARCHITECTURE.md) and [evaluation](EVALUATION.md). The extracted dataset is sufficient. Run `node scripts/check_contracts.mjs` after npm ci to check the schemas.

## 9. Evaluation reporting

Never put invented benchmark results in this README. After running the committed evaluation harness, publish:
- dataset version/hash and number of intents run;
- pass count and task success rate;
- diet/allergen/budget/confirmation violations;
- average tool calls and end-to-end latency;
- estimated model cost and pricing assumptions;
- failed case IDs, root causes and fixes.

See `EVALUATION.md` for definitions.
