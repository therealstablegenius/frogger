# Frogger — Cloudflare Deploy (prepared, not deployed)

Nothing here runs until Howard says go. No domain purchase, no billing change in this package.

## Deploy to a free workers.dev address
1. `node scripts/build-dist.mjs` — builds `dist/` with only the app shell.
2. `node tests/check.mjs` — must be green.
3. Bump `VERSION` in `sw.js` if the app changed since last deploy.
4. `wrangler deploy --config infra/cloudflare/wrangler.toml`
5. Verify the live URL at phone width: Book, Rider (Go online → GPS + screen hold), Safety, install prompt / Add to Home Screen.
6. Howard's iPhone refresh is the acceptance test before announcing anything.

## Custom domain (Howard's pick + purchase approval first)
- Register the domain in Howard's main Cloudflare account, auto-renew + privacy on, price reported before purchase.
- Add the custom domain route to the `frogger` Worker; verify apex + www.
- Email routing (hello@ / riders@) to Howard's Gmail, same pattern as Blueback Gaming / Exotic Bath.

## Watch-outs from Howard's other properties
- Cloudflare Access once gated all Workers behind a login screen — if Frogger shows a sign-in wall, check Zero Trust → Access → Applications before debugging the app.
- GitHub pushes do not update a Worker-served site; deploy the Worker and verify the live URL.
- Keep `dist/` generated, never hand-edited — source of truth is `index.html`.
