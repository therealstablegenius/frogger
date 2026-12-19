# Frogger — Architecture

- `index.html` — the whole app (markup, CSS, pure core logic between CORE markers, UI logic). Opens standalone; hosted, it is an installable PWA.
- `manifest.webmanifest` + `sw.js` + `icon-192/512.png` — install + offline shell. Bump SW VERSION every deploy.
- `tests/check.mjs` — extracts the core from index.html and unit-tests it (single source of truth, no drift).
- State: localStorage trip history + timestamped event log, exportable as JSON.
- Pricing/matching/lifecycle are pure functions in FroggerCore, ready to lift into a Worker/API unchanged.

Next layers (Howard's gates, in order): host on Cloudflare → real maps/geocoding → rider onboarding + verification → dispatch backend (Durable Objects/WebSockets) → Stripe payments + payouts → licensing/insurance per city.
