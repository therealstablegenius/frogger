// Frogger Stripe checkout Worker — PREPARED, NOT DEPLOYED.
// Cash App Pay rides through Stripe Checkout (payment_method_types: cashapp).
//
// Gates before this runs anywhere:
//   1. Howard enables Cash App Pay in the Stripe Dashboard (test mode first).
//   2. STRIPE_SECRET_KEY + STRIPE_WEBHOOK_SECRET set as Worker secrets via
//      secure entry — never in chat, never in code, never in git.
//   3. CHECKOUT_ENABLED flipped to "true" only after a test-mode payment
//      and webhook delivery are verified end to end.
// Payment truth is the webhook. The browser redirect proves nothing.

const PAYMENT_METHOD_TYPES = ['card', 'cashapp']; // Apple Pay rides on card wallets

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === '/api/checkout' && request.method === 'POST') {
      return createCheckout(request, env);
    }
    if (url.pathname === '/api/stripe/webhook' && request.method === 'POST') {
      return handleWebhook(request, env);
    }
    return new Response('Not found', { status: 404 });
  },
};

async function createCheckout(request, env) {
  if (env.CHECKOUT_ENABLED !== 'true') {
    return json({ error: 'checkout_disabled' }, 503);
  }
  const { tripId, amountCents, description, payMethod } = await request.json();
  // Amount must be recomputed server-side from the trip record before launch;
  // trusting a client-sent amount is a prototype-only shortcut, flagged here.
  if (!tripId || !Number.isInteger(amountCents) || amountCents < 50) {
    return json({ error: 'invalid_trip' }, 400);
  }
  const methods = payMethod === 'cashapp' ? ['cashapp', 'card'] : PAYMENT_METHOD_TYPES;
  const params = new URLSearchParams({
    mode: 'payment',
    success_url: `${env.APP_ORIGIN}/?paid=${encodeURIComponent(tripId)}`,
    cancel_url: `${env.APP_ORIGIN}/?cancelled=${encodeURIComponent(tripId)}`,
    'line_items[0][quantity]': '1',
    'line_items[0][price_data][currency]': 'usd',
    'line_items[0][price_data][unit_amount]': String(amountCents),
    'line_items[0][price_data][product_data][name]': description || 'Frogger trip',
    'metadata[trip_id]': tripId,
    // Rider payout split (75%) lands via Stripe Connect transfer on the
    // connected rider account once Connect onboarding exists — not faked here.
  });
  methods.forEach((m, i) => params.set(`payment_method_types[${i}]`, m));

  const resp = await fetch('https://api.stripe.com/v1/checkout/sessions', {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${env.STRIPE_SECRET_KEY}`,
      'Content-Type': 'application/x-www-form-urlencoded',
    },
    body: params,
  });
  const session = await resp.json();
  if (!resp.ok) return json({ error: 'stripe_error', detail: session.error?.message }, 502);
  return json({ url: session.url, sessionId: session.id });
}

async function handleWebhook(request, env) {
  const signature = request.headers.get('stripe-signature') || '';
  const payload = await request.text();
  const valid = await verifyStripeSignature(payload, signature, env.STRIPE_WEBHOOK_SECRET);
  if (!valid) return new Response('Invalid signature', { status: 400 });
  const event = JSON.parse(payload);
  if (event.type === 'checkout.session.completed') {
    const tripId = event.data.object.metadata?.trip_id;
    // TODO(launch): mark trip PAID in the dispatch store, trigger rider
    // payout via Stripe Connect, log to the hash-chained trip record.
    console.log('Frogger payment verified for trip', tripId);
  }
  return json({ received: true });
}

async function verifyStripeSignature(payload, header, secret) {
  if (!secret || !header) return false;
  const parts = Object.fromEntries(
    header.split(',').map((kv) => kv.split('=').map((s) => s.trim())),
  );
  if (!parts.t || !parts.v1) return false;
  if (Math.abs(Date.now() / 1000 - Number(parts.t)) > 300) return false; // replay window
  const key = await crypto.subtle.importKey(
    'raw', new TextEncoder().encode(secret),
    { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'],
  );
  const mac = await crypto.subtle.sign(
    'HMAC', key, new TextEncoder().encode(`${parts.t}.${payload}`),
  );
  const expected = [...new Uint8Array(mac)]
    .map((b) => b.toString(16).padStart(2, '0')).join('');
  return timingSafeEqual(expected, parts.v1);
}

function timingSafeEqual(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status, headers: { 'Content-Type': 'application/json' },
  });
}
