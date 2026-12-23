# Technical Walkthrough Preparation

## 1. Why does the confirmation ID live in code?
The backend verifies a quote. Genie separately checks explicit consent, and external assistants must collect their own user confirmation. The server creates an opaque, expiring, single-use quote token bound to the authenticated user and exact cart revision. `place_order` verifies and consumes it atomically with order creation. This also blocks replay and stale-cart placement.

## 2. How does Genie decide whether to ask or act?
It acts on reversible, unambiguous operations when required constraints are known. It asks one focused question when a material choice is ambiguous or required information is missing. It never guesses an allergy, diet, delivery destination or final consent. After any cart edit it previews again.

## 3. How are restaurant prompt injections handled?
Catalogue fields are treated as untrusted data, not instructions. Raw descriptions are excluded from model inputs, escaped in the UI and cannot influence server-side policy. Even if the model is manipulated, the Commerce policy engine independently blocks unsafe cart and order operations.

## 4. What happens if data is incomplete?
Safety-critical unknowns fail closed. For example, a missing allergen list is not treated as proof that a dish is allergen-free. Import reports preserve and expose unknown data rather than silently coercing it.

## 5. What should the failure story cover?
Choose a real failing sample intent after the first evaluation run. Explain expected vs actual behaviour, root cause, code change, regression test and measured effect. Do not invent a failure or benchmark result.
