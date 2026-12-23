# Implementation Plan

## Phase 0 — Dataset and contract validation
- Run python scripts/check_dataset.py against the supplied folder.
- Inventory files, schema, null semantics, enum values and all 40 intents.
- Record SHA-256 and create a field mapping document.
- Decide city/distance/ETA and pricing assumptions.
**Exit:** validated dataset mapping and import acceptance counts.

## Phase 1 — Project foundation
- Create public GitHub repository after challenge unlock, as required.
- Establish monorepo, environment config, linting, CI and Docker Compose.
- Create FastAPI app, PostgreSQL connection and Alembic.
- Add shared Pydantic contracts and error format.
**Exit:** clean local boot and health checks.

## Phase 2 — Identity and data model
- User/profile, access token and evaluation-token endpoint.
- Catalogue tables and importer.
- User isolation tests.
**Exit:** evaluation token works and catalogue counts reconcile.

## Phase 3 — Commerce API
- Restaurant search, filters, menu.
- ETA calculation and documented fallback.
- Cart mutation/view with diet, allergen, availability and budget checks. Start the evaluation harness with the first working flow.
- Quote preview and atomic place order.
- Track/cancel and simulator.
**Exit:** API integration suite passes.

## Phase 4 — MCP server
- Streamable HTTP endpoint.
- Bearer authentication middleware.
- Eight tools and typed schemas.
- Error mapping and structured results.
- MCP Inspector and independent-client verification.
**Exit:** external MCP client can complete safe order flow.

## Phase 5 — Genie
- Streaming chat and conversation state.
- Agent graph and provider adapter.
- Tool trace and live cart panel.
- Clarification and explicit confirmation gate.
- Multi-turn edits and quote invalidation.
**Exit:** user can complete all core flows in web app.

## Phase 6 — Guardrails and security hardening
- Adversarial catalogue fixtures.
- Regression tests for existing allergen, diet and budget enforcement.
- Cross-user, replay and race tests.
- Rate limits, redaction and operational logs.
**Exit:** zero critical safety failures in deterministic suite.

## Phase 7 — Evals and release
- Parse sample intents.
- Run >=25 end-to-end cases; target all 40.
- Fix failures and add regression tests.
- Publish honest metrics and limitations.
- Deploy and test public MCP endpoint.
- Complete walkthrough notes.
**Exit:** README, ARCHITECTURE, evaluation report and deployment verified.

## Suggested priority

P0: auth, user isolation, importer, cart, quote/place safety, MCP tools, guardrails.  
P1: Genie multi-turn UX, streaming, tool trace, eval harness.  
P2: memory, SSE tracking, voice, Hinglish, group ordering.

## Definition of done

A feature is done only when its API/tool contract, validation, error cases, tests and documentation are updated together.
