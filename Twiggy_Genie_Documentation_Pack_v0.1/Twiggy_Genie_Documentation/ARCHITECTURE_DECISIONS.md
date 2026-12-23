# Architecture Decision Records (ADRs)

## ADR-001: Commerce API is the source of truth
**Status:** Accepted  
**Decision:** All business invariants live in Commerce application services and the database. MCP and Genie are adapters/clients.  
**Reason:** External MCP clients must receive the same safety guarantees as Genie.  
**Consequence:** Tool calls remain thin and reusable.

## ADR-002: PostgreSQL for persistence
**Status:** Accepted  
**Decision:** Use PostgreSQL with relational constraints and transactional order placement.  
**Reason:** Strong transaction and integrity requirements across users, carts, quotes and orders.  
**Consequence:** Schema migrations and indexes must be maintained.

## ADR-003: One-time confirmation quote
**Status:** Accepted  
**Decision:** Preview creates a short-lived, single-use confirmation bound to user and cart revision.  
**Reason:** Prompt-level “ask before ordering” is insufficient against direct MCP calls, retries and replay.  
**Consequence:** Quote storage, expiry, locking and atomic consumption are required.

## ADR-004: Deterministic policy engine
**Status:** Accepted  
**Decision:** Diet, allergens, budget, availability and ownership are validated in server code.  
**Reason:** LLM outputs and catalogue text are untrusted.  
**Consequence:** Dataset attributes must be normalized and unknown safety data handled explicitly.

## ADR-005: Separate order simulator worker
**Status:** Accepted  
**Decision:** Order lifecycle progression runs in a worker, not request handlers.  
**Reason:** Durable transitions survive restarts and do not depend on a client polling request.  
**Consequence:** Worker health and idempotency must be monitored.

## ADR-006: Dataset mapping is explicit
**Status:** Accepted  
**Decision:** Preserve raw source fields and map them into canonical fields with a versioned importer.  
**Reason:** Challenge schema details must not be guessed or silently coerced.  
**Consequence:** Use [the verified mapping](DATASET.md). Preserve public source IDs at all boundaries.
