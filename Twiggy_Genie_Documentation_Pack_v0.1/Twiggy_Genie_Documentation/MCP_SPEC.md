# MCP contract v0.2

Serve Streamable HTTP at /mcp. Authenticate each request with a bearer token. Derive the user and reload the profile server-side. Reject invalid, expired and revoked credentials with HTTP 401. Bind any session to its principal. Validate Origin when present. No tool accepts user_id, prices or address overrides.

[Tool definitions](tools.json) contain the eight inputSchema and outputSchema pairs for tools/list. Return validated structuredContent and a short text summary. Domain failures use isError=true with the structured error shape in the schema. Use the codes in [DRD](DRD.md). Reject unknown arguments. Raw catalogue descriptions never enter prompts. Public restaurant and dish identifiers are source strings. Order IDs are UUIDs. Input budget and max_price are INR rupees. Output monetary fields ending in _paise are integers.

## Discovery and editing

- search_restaurants defaults to profile city, open restaurants and limit 10. Match query against names and cuisine. Apply [eligibility and ETA](DATASET.md) before ranking by rating descending then source ID. Return a cursor only when more results exist.
- get_menu accepts R001-style IDs. Return menu entries with eligibility and blocking reasons. Closed venues are browseable only.
- view_cart returns the one active single-restaurant cart or an empty cart with zero total.
- add_to_cart defaults to add, incrementing by quantity (default 1). set assigns the absolute quantity. remove deletes an existing line. replace swaps replace_dish_id for dish_id in one transaction, retaining old quantity unless supplied. Reject a missing target, duplicate replacement line or a second restaurant. Validate the whole resulting cart before committing. No partial swaps. Use expected_version on conversational edits. A stale edit returns CART_VERSION_CHANGED. Every mutation increments version and invalidates quotes.
- Pass additional constraints on the first mutation and tighten on later edits. Persist them until cart reset. Search is read-only. Reapply the intersection of diets, union of allergens and minimum caps at mutation, preview and placement. Preserve max ETA and spice range across turns. Clarify before relaxing preferences. A caller cannot enforce constraints it never communicates to commerce.

## Checkout

1. preview_order with {} prices the active cart. A hard request cap violation returns BUDGET_EXCEEDED without a token. Above the default budget return an itemized error with the proposed total and any high-value warning. Ask for an explicit one-order budget increase. Only then retry preview with approved_total_paise equal to the recomputed total. Bind this exception to the quote. Never change the profile.
2. Issue a five-minute random confirmation_id bound to user, active cart/version, profile version, constraints, destination, contents and prices. Store only its hash. Supersede earlier previews. Show the full summary. Genie waits for a fresh affirmative reply in the same conversation. An edit or unrelated reply cannot authorize placement.
3. place_order with confirmation_id consumes an ordinary quote. For totals strictly above 200000 paise, the first confirmed call instead records a challenge and returns HIGH_VALUE_CONFIRMATION_REQUIRED with a fresh challenge_id and total. No order exists yet. Reject unsolicited acknowledgements. Ask again showing the exact total. Only a separate call with the original confirmation_id and matching challenge_id may place. Store the challenge hash and expiry bounded by the quote. A boolean cannot skip this step. External clients are responsible for collecting human consent. The server verifies protocol state, not human presence.
4. Lock the cart, profile and quote in consistent order. Revalidate ownership, active status, snapshot, expiry, eligibility, availability and totals. Consume both tokens, insert order, items and PLACED event, then close the cart in one transaction. A competing quote for the same cart must fail. For optional idempotency_key, scope by user and operation, compare request digest and replay only the matching prior receipt. Reject conflicting reuse. Use a fresh key for the challenge response.
5. track_order returns the owner's timeline. cancel_order locks the order and applies the same transition rules as the worker. Hide other users' orders as RESOURCE_NOT_FOUND.

## Acceptance

Verify initialization, tools/list, valid and invalid tools/call, output validation, reconnect and user isolation in MCP Inspector and an independent client. Exercise edits, expiration, replay, replacement failure and both confirmation paths.
