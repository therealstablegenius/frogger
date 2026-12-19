# Sending Frogger out — status & the one step that's Howard's

Prepared 2026-12-18 at Howard's direction ("send this to git, cloudflare,
prepare for aws"). Prep only: nothing pushed, deployed, or provisioned.

## Git / GitHub
- Local git repo initialized, first commit made, `.gitignore` keeps build
  output and video renders out.
- BLOCKED (known platform limit): Muse's GitHub app cannot create repos
  (403). Howard's one step: create an empty private repo named `frogger`
  under his account, then Ziggy runs:
    git remote add origin https://github.com/<account>/frogger.git
    git push -u origin main

## Repo description (GitHub About)
> Frogger — Uber for motorcycles. A phone-first PWA for motorcycle passenger rides (Hop On) and package deliveries (Express Drop) in Kansas City: GPS pinpoint booking, geofencing, rider profiles, transparent pricing — rider keeps 75%, no surge — and Cash App Pay via Stripe. Deliveries first. Own the zone.

Topics: `motorcycle` `rideshare` `courier` `same-day-delivery` `pwa` `kansas-city` `geofencing` `stripe` `cash-app-pay`

## Cloudflare
- Worker config ready: `infra/cloudflare/wrangler.toml` (name `frogger`,
  serves `dist/`). Build verified (`node scripts/build-dist.mjs`).
- NOT deployed. Deploy waits on Howard's call: free workers.dev address or
  a registered Frogger domain. After deploy: verify live at phone width,
  and check Cloudflare Access isn't gating it (lesson from Living Cipher).

## AWS
- Prep only: `infra/aws/` architecture + Terraform skeleton, all resources
  commented out. No account changes, no billing. Apply requires Howard's
  explicit go on a reviewed plan.
