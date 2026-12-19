# Frogger on AWS — PREPARED ONLY. Nothing provisioned, nothing billed.

Howard directed prep 2026-12-18. Standing rule: no AWS resources, accounts,
or billing without Howard's explicit go-ahead on the exact step.

## Target architecture (when Howard says go)
- **Static app**: S3 (private) + CloudFront — mirror of the Cloudflare build
  in `dist/`. Cloudflare stays primary; AWS is the scale/backup path.
- **Dispatch backend**: API Gateway + Lambda (Node) — trip requests, matching,
  geofence checks; the A-PNT validation logic ports from `apnt/` and the
  in-app core.
- **Data**: DynamoDB (trips, riders, courier plans) — on-demand billing,
  hash-chained trip log pattern from the in-app event log.
- **Auth**: Cognito user pools (customers / riders / admin) — replaces the
  prototype's local-only admin before any real launch.
- **Payments**: Stripe stays the processor (Cash App Pay via Stripe);
  webhook lands on a dedicated Lambda with signature verification —
  see `infra/stripe/checkout-worker.js` for the reference logic.
- **Media**: pitch film + rider profile photos in S3 with CloudFront signed
  URLs (photos never public by default).

## Cost posture
All serverless/on-demand at pilot scale; the only fixed-ish costs are
hosted zone/certs (pennies) — but NOTHING is created by this prep.
Estimated pilot run-rate to be modeled before any `terraform apply`.

## Files
- `main.tf` — provider + variable skeleton with resources commented out.
  Uncommenting is not authorization; apply requires Howard's go + a
  reviewed plan output.
