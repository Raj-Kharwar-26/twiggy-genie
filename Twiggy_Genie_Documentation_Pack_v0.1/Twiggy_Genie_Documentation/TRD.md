# Technical Requirements Document (TRD)

**Version:** 0.2  
**Status:** Proposed implementation baseline

## 1. Architecture constraints

- The Commerce API is the system of record.
- MCP is an authenticated interface over commerce use cases, not a second business-logic implementation.
- Genie and external MCP clients use the same MCP tools.
- Deterministic policies execute in server code, independent of LLM output.
- Order placement is transactional and idempotent.
- Dataset import is repeatable and preserves source provenance.

## 2. Technology selection

| Concern | Choice | Reason |
|---|---|---|
| Web UI | Next.js + TypeScript | Streaming UI, mature ecosystem |
| API | FastAPI + Pydantic | Typed HTTP contracts and async support |
| MCP | Official MCP Python SDK | Standard MCP protocol and Streamable HTTP |
| Agent | LangGraph | Explicit state, controlled loops and checkpointable conversation |
| Model access | Provider adapter | Swap model vendor without rewriting policy/tool code |
| Database | PostgreSQL | Transactions, constraints, relational commerce data |
| ORM/migrations | SQLAlchemy 2.x + Alembic | Explicit schema and controlled migrations |
| Worker | Separate Python worker | Order simulator isolated from request handlers |
| Testing | pytest + HTTPX | Unit and API integration coverage |
| Frontend tests | Playwright | User journey and confirmation UX coverage |
| Observability | Structured JSON logs + OpenTelemetry-compatible traces | Correlation across agent, MCP and API |

## 3. Runtime services

1. `web`: Genie interface and authenticated session.
2. `commerce-api`: users, profiles, restaurants, menus, carts, quotes and orders.
3. `mcp-server`: Streamable HTTP endpoint and MCP tool adapters.
4. `agent-runtime`: conversation state, model adapter, tool orchestration and clarification logic.
5. `order-worker`: deterministic order lifecycle simulator.
6. `postgres`: persistent state.

The agent runtime may initially be deployed within the web backend, but should remain a separate module with a stable interface.

## 4. API and protocol requirements

- REST base path: `/api`
- MCP path: `/mcp`
- JSON request/response bodies.
- Pydantic schemas validate all inbound API and MCP arguments.
- Bearer tokens identify the user; user identity is never accepted from a tool argument.
- Errors use stable machine-readable codes and safe human-readable messages.
- MCP tool results return structured content and concise text summaries.
- Use request/correlation IDs across service boundaries.

## 5. Authentication

- Passwords: Argon2id or bcrypt with current safe parameters.
- Session/token: cryptographically random opaque bearer token; store only a hash in the database. JWT is acceptable for web sessions, but the evaluation token should be opaque and revocable.
- MCP auth middleware resolves bearer token to user ID and profile.
- Tokens must expire or be revocable; test-token lifetime must be documented.
- Rate-limit authentication and evaluation-token creation.
- Do not log Authorization headers or raw tokens.

## 6. Database requirements

- PostgreSQL with foreign keys and check constraints.
- Monetary values use integer paise or `NUMERIC(10,2)`; never binary floating point.
- Store timestamps in UTC; serialize ISO-8601.
- Use explicit migrations.
- Use transaction isolation/locking for quote consumption and order creation.
- Index search filters and user-owned resources.

## 7. Search and ETA

Restaurant search filters must be applied server-side. ETA should be calculated using a documented formula:

`ETA_minutes = maximum_line_prep_minutes + travel_minutes`

Follow [simulation rules](DATASET.md). For a baseline distance model, use restaurant coordinates and a deterministic distance estimate. The travel-speed assumption and rounding rule must be documented and covered by tests. If coordinates are missing, do not fabricate a precise distance-based ETA; return an explicit unavailable/estimated status or use a documented fallback accepted by the evaluator.

## 8. Order simulator

The worker advances valid orders through the required state sequence. It must:
- use persisted state, not in-memory-only timers;
- avoid duplicate transitions on retries;
- stop at terminal states;
- record transition timestamps;
- expose current state through `track_order`;
- support deterministic/accelerated mode for tests.

## 9. Agent runtime

- Model sees tool descriptions and untrusted restaurant/menu data clearly delimited as data.
- Agent has a bounded tool-call/iteration budget.
- Tool arguments are validated by MCP and Commerce API.
- Policy decisions are not delegated to model reasoning.
- Agent asks for clarification when constraints cannot be resolved safely.
- Cart changes invalidate previous quotes.
- Any change after preview requires a new preview and new confirmation.
- Explicit “yes” is interpreted in context only when it refers unambiguously to the latest preview.

## 10. Deployment requirements

- Separate development, test and production configuration.
- TLS at public ingress.
- Managed PostgreSQL with backups.
- Secrets via platform secret store.
- Health/readiness endpoints.
- Database migration step in release process.
- Worker process deployed separately.
- Logs redact tokens, credentials, addresses and unnecessary personal data.

## 11. Environment variables (initial)

```dotenv
APP_ENV=development
DATABASE_URL=postgresql+psycopg://...
TOKEN_PEPPER=replace-with-secret
EVAL_TOKEN_ENABLED=true
EVAL_TOKEN_TTL_SECONDS=86400
CONFIRMATION_TTL_SECONDS=300
ORDER_SIMULATOR_ENABLED=true
ORDER_SIMULATOR_INTERVAL_SECONDS=15
LLM_PROVIDER=gemini
LLM_API_KEY=
LLM_MODEL=
WEB_ORIGIN=http://localhost:3000
API_BASE_URL=http://localhost:8000
```

Never commit `.env`. `.env.example` contains placeholders only.

## 12. Operational requirements

Metrics: request count, error rate, API latency, MCP tool latency, agent turn latency, model token usage/cost, order transition count, rejected policy checks and expired confirmation count.

Alerts: elevated 5xx, database connection failures, worker stalled, repeated auth failures and unexpected policy bypass indicators.
