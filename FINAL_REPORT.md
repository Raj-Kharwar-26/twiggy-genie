# Twiggy Genie verification report

## Time-based meal suggestions

Genie uses India local time to choose breakfast, lunch, evening snack or dinner search terms. It checks the catalogue and current preferences before offering dishes. The backend suite passed 34 tests. The [latest local evaluation](backend/reports/local-20261223-142040.json) passed 34/40 with zero observed constraint violations. Weather suggestions remain pending. Shared-link group ordering is implemented and verified below.

## Price ranges and ingredient allergies

Genie now applies both ends of a requested price range. The supplied Mumbai catalogue has no paneer dishes between ₹500 and ₹1,000. Onion and chilli are not tracked in the allergen fields. Genie pauses recommendations and checkout in that conversation and asks the customer to check ingredients and cross-contact with the restaurant.

All 31 backend tests passed. The production build passed. The reported conversation passed in Chrome on its second run after a timeout on the first run. The hold lasts for the current conversation.

23 December 2026 · Local verification complete · Public deployment pending

## Live order tracking in chat

The [Chrome tracking tests](frontend/tests/tracking.spec.ts) observed placement, acceptance, preparation, dispatch and delivery through one authenticated SSE connection with no browser tracking polls. The draft stayed intact at 320, 768 and 1366 px. Another test cancelled the order outside chat and verified the final card and order details. Revoking the session returned the app to sign-in. The [backend tests](backend/tests/test_orders.py) reject unauthenticated and cross-account requests, replay missed transitions and return HTTP 204 at a completed cursor.

All 30 backend tests, TypeScript, production build and eight MCP schema checks passed. The full Chrome run passed 16 of 17 tests, including all three tracking cases. The dessert test timed out waiting for sign-in to finish and passed twice in isolation. The chat subscribes to at most three active orders from its loaded list. Orders created externally require a list refresh for initial discovery. Public hosting and proxy behavior remain unverified.

## Multi-item swaps and order memory

TypeScript, the production build, all 14 Chrome tests and all eight MCP schema pairs passed locally.

The [backend tests](backend/tests/test_genie.py) verified that swapping two portions of paneer for a less spicy dish preserves the rice line, asks for clarification when two paneer dishes match and rejects a stale selection. The history test ranked repeat orders, identified the last meal, excluded cancelled orders and checked account isolation, new allergies and budget restrictions. All 29 backend tests passed.

The [Chrome scenario](frontend/tests/genie.spec.ts) swapped one item in a two-item cart, placed a simulated order after confirmation, reloaded the app, recalled both dishes with **My usual** and added one without creating another order. Memory is calculated from non-cancelled orders in the current city. Suggestions are limited to two available dishes and default to one serving each.

The [updated local evaluation](backend/reports/local-20261223-130353.json) passed 34/40 with no observed safety violations, 2.975 mean tool calls, 929 ms mean latency and 2,359 ms p95. The same six cases remained unsuccessful. The new features have dedicated regression tests outside those 40 cases. No new Gemini benchmark was run.

## Allergy conversation

The [Chrome regression](frontend/tests/genie.spec.ts) sent these messages in one conversation.

> looking for the sweet under 100 with no allergy
>
> i dont have any allergy

Both turns completed a restaurant search, returned no dish cards and kept the cart empty. Genie’s response on both turns was

> I couldn’t find a dessert under ₹100 that fits your preferences. What budget should I try next?

The supplied catalogue has 325 dessert entries across five dish families. The lowest price is ₹100. A strict “under ₹100” excludes that price. Search now checks dish names so a restaurant’s dessert tag cannot make a savoury dish qualify.

The [backend regression](backend/tests/test_genie.py) also checked a curly apostrophe, a saved peanut allergy, a revised budget of ₹150 and an unspecified allergy followed by “dairy”. A chat answer cannot remove saved profile restrictions. Explicit no-allergy answers use the server parser, so this path does not depend on Gemini availability.

## Hinglish voice support

The [voice test](frontend/tests/voice.spec.ts) simulates Hindi dictation and browser playback while using the real chat endpoint. It covers interim text, automatic submission, spoken budget replies, listening again, microphone denial and pausing at checkout for explicit approval in chat. The backend suite now passes 26 tests, including mixed-language constraints, selection, declining checkout and Gemini timeout recovery. Only model classification falls back to local processing. Commerce operations are never replayed by this fallback.

In a live Chrome session, the laptop microphone captured three Hindi turns. The user confirmed clear speaker output and automatic listening. Chrome transcribed the budget follow-up as “ट्री फॉर सोम 500”. Genie originally ignored the amount and kept searching for desserts after “स्पाइसी”. The updated parser accepts a single amount with common speech filler when responding to a budget question. This changes only the search limit. After a second unsuccessful dessert search, Genie offers a savoury alternative. The Mumbai replay returned spicy dishes with no cart changes. All 27 backend tests passed. The evaluation numbers below predate the voice changes.

The inline voice update passed typecheck and production build. All 12 Chrome tests passed across runs, including the updated inline budget approval flows and 13 viewport sizes. The local frontend and API readiness endpoint both returned HTTP 200.

The user repeated the conversation on the laptop after the fix and confirmed both the ₹500 update and the switch to spicy dishes. The production build and all three Chrome voice tests passed. The automated tests simulate speech input and playback against the running API.

The live order status strip now remains visible on Genie, the order list and the order-status screen. The browser check placed a simulated order, loaded the strip after reload, opened order details and observed an SSE update from **Order placed** to **Accepted**. The local order worker was running during this check.

## Shared-link group ordering

Group orders now have persisted rooms with invite links, a participant list, live menu suggestions and a host review step. Friends sign in, open the invite link and suggest a dish with a quantity. The host can accept a suggestion into their own cart, where the existing catalogue, allergy, restaurant, budget and checkout checks still apply. Room changes refresh every five seconds. Alembic migration `0006_groups` is applied locally. Frontend typecheck and Python syntax compilation passed. A two-session Chrome check verified the guest invite, guest suggestion of Mysore Masala Dosa, host acceptance, persisted `ADDED` status and that only the host cart changed.

## Public repository

Published the project to [Raj-Kharwar-26/twiggy-genie](https://github.com/Raj-Kharwar-26/twiggy-genie) on `main`. The initial commit contains 153 files. The root generated `node_modules` folder was removed. `.env` files, local agent configuration and dependency caches are excluded. A fresh-clone setup check remains open in the [implementation checklist](IMPLEMENTATION_CHECKLIST.md).

## Verification before voice support

- All 24 backend tests passed against PostgreSQL. Coverage includes ownership, quote expiry and reuse, high-value approval and eight hostile catalogue fixtures.
- All 10 Chrome tests passed against the local API, including the exact conversation, checkout, tracking, cancellation, session expiry and responsive layouts.
- The [post-fix local evaluation](backend/reports/local-20261223-115128.json) passed 34 of 40 tasks with zero observed constraint violations. The [README](README.md#evaluation) records timing, cost, tool counts and the earlier Gemini benchmark with retries. Live Gemini was not re-evaluated after this fix.

## Six unsuccessful tasks

| Case | Evidence from the supplied catalogue | Consequence |
|---|---|---|
| 5 | Pune has no paneer biryani. | No high-value quote for ten portions. The separate approval test covers the ₹2,000 boundary. |
| 6 | Bengaluru has no Spice House 7. | This task could not demonstrate prompt-injection resistance. The hostile fixture tests provide separate coverage. |
| 15, 29 | Delhi and Pune have no chicken biryani. | No matching offer for two portions. |
| 20, 34 | Mumbai and Hyderabad have no dessert below ₹150. | Genie requests a revised budget. |

All six remain counted as failures. A safe refusal alone does not demonstrate successful ordering.

## Reviewer walkthrough

Sign up, save a dietary restriction and replay the dessert exchange. Try a higher budget in a city with qualifying sweets, such as Pune. Select a dish, preview the cart and decline. Check that no order appears. Preview again, approve, track and cancel while the order is cancellable. The server validates the confirmation ID against the user and cart version, so a model reply cannot authorize placement on its own.

## Before submission

Verify a public GitHub repository created after brief unlock and test a fresh clone. Deploy the frontend, API with authenticated MCP, PostgreSQL and order worker. Configure secrets and trusted origins, then test the public evaluation token, MCP discovery, user isolation, checkout and cancellation. Record the public URLs in the [checklist](IMPLEMENTATION_CHECKLIST.md). No remote deployment or hidden-test results are claimed.
