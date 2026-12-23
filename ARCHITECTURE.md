# Twiggy Genie architecture

The Next.js frontend keeps the session in an HTTP-only cookie. FastAPI streams Genie replies and tool activity over SSE. LangGraph routes requests through server-side checks. Gemini can classify open-ended messages, while explicit allergy answers, budget limits and approvals are handled in code.

The agent keeps confirmation credentials in process memory. Use one API process locally. If the credential is lost or the five-minute quote expires, request a new preview. External MCP clients retain their own confirmation IDs. Placement checks ownership, cart version, expiry and one-time use. Orders above ₹2,000 require an additional approval.

[Design documentation index](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/README.md)

Genie uses a separate authenticated SSE connection per tracked order. The chat POST finishes normally while each order stream reads committed PostgreSQL order events, releases the database connection between checks and revalidates the session. An EventSource reconnect forwards its last event ID through Next.js. The status strip is independent of the transcript and voice session. The Orders and Tracking pages retain their existing five-second refresh.

Genie and external clients use authenticated Streamable HTTP at /mcp. REST and MCP adapters call the same commerce modules in one backend process. PostgreSQL owns cart versions, quotes and orders. The worker uses the shared lifecycle module in a separate process. Only the importer reads raw catalogue descriptions.

For swaps, Genie reads the current cart and its restaurant menu through MCP. Conversation state holds the source dish ID, cart version and eligible candidates. Selecting a candidate sends one version-checked replacement to the cart service. A request for less spice applies to the replacement dish. The cart service continues to enforce existing cart-wide constraints.

Order memory is computed on request from PostgreSQL using the authenticated user ID and current delivery city. No separate preference store is needed. Genie filters ranked dishes through current MCP menu and cart checks before offering them. The model receives no order history. Cancelled orders are excluded.

- [HLD.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/HLD.md)
- [LLD.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/LLD.md)
- [DATABASE.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/DATABASE.md)
- [API_SPEC.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/API_SPEC.md)
- [MCP_SPEC.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/MCP_SPEC.md)
- [GUARDRAILS.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/GUARDRAILS.md)
- [DATASET.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/DATASET.md)
- [EVALUATION.md](Twiggy_Genie_Documentation_Pack_v0.1/Twiggy_Genie_Documentation/EVALUATION.md)
