# High-Level Design (HLD)

## 1. Context

External MCP clients and the Genie web app access the same commerce capabilities. The Commerce API is the only system of record. The agent may recommend and orchestrate, but the backend enforces all invariants.

## 2. System context diagram

```mermaid
flowchart LR
    U[User] --> C[External MCP Client]
    U --> W[Genie Web App]
    C -->|Streamable HTTP + Bearer| M[MCP Server]
    W --> A[Genie Agent Runtime]
    A -->|MCP tool calls| M
    M --> S[Commerce Application Services]
    S --> DB[(PostgreSQL)]
    WK[Order Simulator Worker] --> S
    DS[Dataset Importer] --> DB
```

## 3. Container view

```mermaid
flowchart TB
    subgraph Client
      WEB[Next.js Genie UI]
      EXT[Claude / ChatGPT / Cursor / MCP Inspector]
    end
    subgraph Runtime
      AG[Agent Runtime]
      MCP[MCP Streamable HTTP]
      API[FastAPI Commerce API]
      JOB[Order Simulator]
    end
    subgraph Data
      PG[(PostgreSQL)]
      RAW[Raw Dataset + Import Artifacts]
    end
    WEB --> AG
    EXT --> MCP
    AG --> MCP
    MCP -->|in-process commerce services| API
    API --> PG
    JOB -->|shared lifecycle module| PG
    RAW --> API
```

## 4. Service responsibilities

- **Genie UI:** streaming chat, conversation history, tool-call trace, cart panel, confirmation controls.
- **Agent runtime:** intent parsing, state management, clarification, MCP invocation and response narration.
- **MCP server:** protocol endpoint, bearer authentication, tool registration and typed input/output mapping.
- **Commerce API:** profile, catalogue, search, cart, quote, order and policy use cases.
- **Order worker:** persisted lifecycle transitions.
- **PostgreSQL:** durable data and transaction boundaries.
- **Importer:** source validation, normalization, upsert and import report.

## 5. Deployment topology

```mermaid
flowchart TB
    B[Browser / MCP Client] --> EDGE[TLS Ingress]
    EDGE --> V[Next.js Hosting]
    EDGE --> APP[Container: API + MCP]
    APP --> PG[(Managed PostgreSQL)]
    WORKER[Worker Container] --> PG
    APP --> OBS[Logs / Metrics / Traces]
    WORKER --> OBS
```

For a small challenge deployment, API and MCP may share one process/container while retaining separate modules and routes. Worker remains a separate process to avoid request-lifecycle coupling.

## 6. Data flow: MCP order

```mermaid
sequenceDiagram
    participant U as User
    participant C as MCP Client
    participant M as MCP Server
    participant P as Policy/Commerce
    participant D as PostgreSQL
    U->>C: Request food
    C->>M: search_restaurants
    M->>P: Search with authenticated user context
    P->>D: Query catalogue
    D-->>P: Restaurants and dishes
    P-->>M: Eligible results
    M-->>C: Structured tool result
    C->>M: add_to_cart
    M->>P: Validate and mutate cart
    P->>D: Persist cart
    C->>M: preview_order
    M->>P: Revalidate and create quote
    P->>D: Save expiring confirmation
    M-->>C: Preview + confirmation ID
    U->>C: Explicit yes
    opt Above INR 2000
        C->>M: place_order with confirmation ID
        M-->>C: Challenge ID and total
        U->>C: Second explicit yes
    end
    C->>M: place_order with confirmation and challenge if issued
    M->>P: Atomic quote consumption
    P->>D: Create order + consume quote
    M-->>C: Order receipt
```

## 7. Trust boundaries

1. Browser/user input → agent.
2. Model output → MCP tool arguments.
3. External MCP client → MCP server.
4. Catalogue dataset → agent and UI.
5. API/MCP → database.
6. Worker → order lifecycle.

Validate at every boundary. The model and catalogue are untrusted. Authenticated server context and database constraints are trusted.

## 8. Scalability and reliability

- Stateless API/MCP replicas; shared PostgreSQL state.
- Connection pooling and bounded query timeouts.
- Index city/open status, restaurant cuisine, dish restaurant/price/diet flags and user-owned cart/order lookups.
- Worker uses row locking or `FOR UPDATE SKIP LOCKED` to claim due transitions.
- Retry transient failures with bounded exponential backoff.
- Use idempotency and unique constraints for order creation.
- Cache catalogue reads only with explicit invalidation/versioning; never cache user cart/quote authorization decisions.

## 9. Availability and failure behaviour

- Database unavailable: fail closed; no cart mutation or order placement.
- LLM unavailable: MCP commerce tools remain independently usable; Genie reports temporary agent unavailability.
- Worker unavailable: order remains in current state and is advanced after recovery.
- MCP client disconnect: no implicit order placement; tool result can be safely retried where idempotent.
- Quote expired or cart changed: require a fresh preview.
