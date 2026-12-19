# Frogger Payments — Stripe + Cash App Pay

Howard directed 2026-12-18: add Stripe Cash App Pay.

## What exists now
- App payment selector: **Cash App Pay** (default), Card, Apple Pay — all via Stripe.
- `checkout-worker.js` — prepared Cloudflare Worker: Checkout Session creation
  with `payment_method_types: ['card', 'cashapp']`, webhook signature
  verification (HMAC + replay window), checkout disabled by default.
- Admin screen shows payment status and gates.

## What does not exist yet (honest gates)
1. Cash App Pay enabled in Howard's Stripe Dashboard (Settings → Payments →
   Payment methods), test mode first. Verify availability/fees there — do not
   trust any number not read from the dashboard.
2. `STRIPE_SECRET_KEY` + `STRIPE_WEBHOOK_SECRET` as Worker secrets via secure
   entry. Never in chat, code, or git.
3. Server-side amount recomputation from the trip record (the prepared worker
   flags the client-amount shortcut in a comment).
4. Stripe Connect rider onboarding for the 75% payout split + tax reporting.
5. Test-mode end-to-end: Cash App Pay checkout, webhook received, trip marked
   paid, refund path tested. Only then `CHECKOUT_ENABLED=true`.

## Rules
- Payment truth is the webhook, never the browser redirect.
- No real-money trips before insurance/licensing for that service type
  (see GO-LIVE-CHECKLIST.md) — payment readiness does not waive those gates.
