# Deployment and Operations

## 1. Deployment topology

- Provider selected: Render.
- Next.js frontend: Render Docker web service, free plan.
- FastAPI + MCP: Render Docker web service, free plan, supporting Streamable HTTP.
- Order simulator: embedded in the API process for the free demo; transitions pause while the free API is asleep and catch up after wake.
- PostgreSQL: Render managed PostgreSQL in the Singapore region.
- Secrets: Render environment secret (`LLM_API_KEY`); never commit the value.
- Blueprint: repository-root `render.yaml`.
- Frontend-to-API uses the API's public HTTPS URL via the same-origin Next.js proxy. Render free web services cannot receive private-network traffic.
- Service-to-DB traffic uses the Render private database connection string.
- API readiness check: `/health/ready`; evaluation token route remains disabled.
- First API deployment applies Alembic migrations and imports the bundled catalogue. Repeated imports of the same dataset digest are skipped.

Free plan limits: Render gives the workspace 750 free web-service hours per month; both web services draw from this shared pool and sleep after 15 minutes without inbound traffic. The free PostgreSQL instance has a 1 GB limit, no backups and a 30-day expiration. Export or upgrade the database before expiry to retain data. This configuration is for a no-cost demo, not durable production hosting. Remote URLs and health, MCP, auth-isolation and order-flow checks are pending Render account sign-in and first deployment.

## 2. Release sequence

1. Build and scan images.
2. Run automated test suite.
3. Back up database.
4. Apply Alembic migrations.
5. Deploy API/MCP.
6. Deploy worker.
7. Deploy frontend.
8. Run health checks and MCP `tools/list`.
9. Run a synthetic safe test flow.
10. Monitor errors, latency and worker progress.

## 3. Health endpoints

- `GET /health/live`: process alive.
- `GET /health/ready`: database and required dependencies ready.
- Do not expose secrets, environment variables or internal stack traces.

## 4. Production safeguards

- `EVAL_TOKEN_ENABLED=false` by default.
- Strong secrets and TLS.
- CORS restricted to deployed web origin.
- Rate limits on auth, eval token and expensive search/agent routes.
- Database backups and tested restore procedure.
- Structured logs with token/address redaction.
- Separate DB roles for app and migration.
- Restrict admin/import routes.

## 5. Rollback

- Keep backward-compatible migrations where practical.
- If release fails, roll back application image first.
- Do not reverse destructive migrations without a tested recovery plan.
- Preserve order and quote audit records.

## Evaluator environment

Set EVAL_TOKEN_ENABLED=true on the isolated challenge deployment. Exercise POST /api/eval/token twice without pre-existing credentials, confirm distinct users and connect both tokens to /mcp. Verify isolation, synthetic checkout and the configured 86400-second evaluation token lifetime. Keep this route disabled on unrelated production deployments.
