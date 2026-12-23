# Twiggy Genie frontend

Use Node 24. Start the [FastAPI service and worker](../backend/README.md) with PostgreSQL migrated and the catalogue imported. The frontend expects the API at `http://127.0.0.1:8000`. To use another API host, set the server-only `TWIGGY_API_URL` in `.env.local` without a trailing slash.

```sh
npm ci
npm run dev
```

Open [Twiggy Genie](http://localhost:3000). Create an account with an email and a password of at least eight characters. Complete the address and preferences screens to submit registration. Use sample delivery details for this simulated service. The address is saved as entered. Delivery estimates use city-centre coordinates because there is no geocoder.

The same-origin Next.js API route keeps the FastAPI bearer token in an HTTP-only, SameSite cookie. Use HTTPS outside local development. The menu, profile, cart, preview, order history, tracking and cancellation use FastAPI. Cart edits use the server version. A replacement cart is validated before the old items are removed. An over-budget cart needs separate approval at preview, and orders above ₹2,000 require a second confirmation. The worker advances simulated orders every 15 seconds.

Genie streams replies and tool activity from the authenticated backend. Try “spicy veg under 500”, “add the first one”, then “checkout”. Read the preview before confirming. “New chat” resets the conversation and keeps the current cart. Reloading also starts a fresh conversation. See the [backend guide](../backend/README.md) for the local classifier and optional Gemini setup.

Food photos are illustrative and unmatched dishes use the brand mark. Group ordering shares the same device and cart. Voice input depends on browser speech recognition and may use the browser vendor’s speech service. Users can type or edit the transcript before submitting.

## Checks

Run `npm run typecheck`, `npm run build` and `npm test`. Playwright starts a production server on port 3012 and uses Chrome. Use a local development or test database. The tests create unique accounts under example.com and simulated orders. They require the imported Bengaluru catalogue and a running API.
