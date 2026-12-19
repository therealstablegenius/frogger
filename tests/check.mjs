// Frogger core tests — extract the pure logic from index.html (single source of truth).
import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const core = html.split('/* CORE START — pure logic, unit-tested in tests/check.mjs */')[1]
  .split('/* CORE END */')[0];
const C = new Function(core + '; return FroggerCore;')();

let passed = 0;
const ok = (name, fn) => { fn(); passed++; console.log('ok -', name); };

ok('viewport meta present for phone width', () =>
  assert.match(html, /name="viewport" content="width=device-width, initial-scale=1/));
ok('manifest + service worker wired', () => {
  assert.match(html, /manifest\.webmanifest/);
  assert.match(html, /serviceWorker.*register\('sw\.js'\)/s);
});
ok('prototype honesty banner present', () =>
  assert.match(html, /no real rider is dispatched and no payment is taken/));

ok('route: 18th & Vine to Downtown is a short hop', () => {
  const r = C.route('vine', 'downtown');
  assert.ok(r.miles > 0.6 && r.miles < 3, `miles=${r.miles}`);
  assert.ok(r.minutes >= 4);
});
ok('route: airport run is the long one', () => {
  const r = C.route('downtown', 'airport');
  assert.ok(r.miles > 15 && r.miles < 25, `miles=${r.miles}`);
});
ok('route: unknown place throws', () => assert.throws(() => C.route('x', 'downtown')));

ok('ride price: minimum fare applies on tiny hop', () => {
  const p = C.priceRide('hop', 0.6, 4);
  assert.equal(p.total, 9.00 + C.BOOKING_FEE);
  assert.equal(p.minimumApplied, true);
});
ok('ride price: tour costs more than hop, rider keeps 75%', () => {
  const hop = C.priceRide('hop', 10, 25), tour = C.priceRide('tour', 10, 25);
  assert.ok(tour.total > hop.total);
  assert.equal(hop.riderEarns, Math.round((hop.total - C.BOOKING_FEE) * 0.75 * 100) / 100);
});
ok('delivery price: size + fragile fees stack', () => {
  const s = C.priceDelivery('S', false, 5, 13);
  const l = C.priceDelivery('L', true, 5, 13);
  assert.equal(Math.round((l.total - s.total) * 100) / 100, 8.00);
});

ok('validate: ride needs helmet + weather acks', () => {
  const e = C.validateRequest({ mode: 'ride', fromId: 'vine', toId: 'downtown' });
  assert.equal(e.length, 2);
});
ok('validate: same pickup/drop-off refused', () => {
  const e = C.validateRequest({ mode: 'ride', fromId: 'vine', toId: 'vine',
    helmetAck: true, weatherAck: true });
  assert.match(e[0], /same place/);
});
ok('validate: overweight package refused', () => {
  const e = C.validateRequest({ mode: 'delivery', fromId: 'vine', toId: 'downtown',
    contents: 'Anvil', weightLb: 60, prohibitedAck: true });
  assert.match(e.join(' '), /too much for a motorcycle/);
});
ok('validate: clean delivery passes', () => {
  const e = C.validateRequest({ mode: 'delivery', fromId: 'vine', toId: 'downtown',
    contents: 'Documents', weightLb: 1, prohibitedAck: true });
  assert.deepEqual(e, []);
});

ok('lifecycle: forward steps only, cancel before completion', () => {
  assert.equal(C.canTransition('requested', 'matched'), true);
  assert.equal(C.canTransition('requested', 'arrived'), false);
  assert.equal(C.canTransition('in_progress', 'cancelled'), true);
  assert.equal(C.canTransition('completed', 'cancelled'), false);
});
ok('matching: nearest eligible rider wins, class respected', () => {
  const riders = [
    { name: 'Far tour', online: true, helmet: true, delivery: true, classes: ['hop', 'tour'], etaMin: 9 },
    { name: 'Near hop', online: true, helmet: true, delivery: true, classes: ['hop'], etaMin: 3 },
    { name: 'Offline', online: false, helmet: true, delivery: true, classes: ['hop', 'tour'], etaMin: 1 },
    { name: 'No helmet', online: true, helmet: false, delivery: true, classes: ['hop', 'tour'], etaMin: 2 },
  ];
  assert.equal(C.matchRider(riders, { mode: 'ride', clsId: 'hop' }).name, 'Near hop');
  assert.equal(C.matchRider(riders, { mode: 'ride', clsId: 'tour' }).name, 'Far tour');
  assert.equal(C.matchRider([], { mode: 'delivery' }), null);
});
ok('weight cap is 30 lb per Howard spec: 30 passes, 31 refused', () => {
  const base = { mode: 'delivery', fromId: 'vine', toId: 'downtown',
    contents: 'Box', prohibitedAck: true };
  assert.deepEqual(C.validateRequest({ ...base, weightLb: 30 }), []);
  assert.match(C.validateRequest({ ...base, weightLb: 31 }).join(' '), /Over 30 lb/);
});
ok("Howard's labels: Hop On / Express Drop / Live Grid", () => {
  assert.match(html, /Hop On \(Ride\)/);
  assert.match(html, /Express Drop/);
  assert.match(html, /Frogger Live Grid/);
});
ok('rider online: Wake Lock + GPS watch, both stop offline', () => {
  assert.match(html, /navigator\.wakeLock\.request\('screen'\)/);
  assert.match(html, /visibilitychange/);
  assert.match(html, /watchPosition/);
  assert.match(html, /clearWatch/);
  assert.match(html, /GPS stays on this device until the dispatch backend/);
});
ok('application: complete courier application passes', () => {
  assert.deepEqual(C.validateApplication({ name: 'Test Rider', contact: '816-555-0100',
    bike: '2022 Honda Rebel 1100', years: 5, role: 'courier',
    endorsementAck: true, insuranceAck: true, backgroundAck: true }), []);
});
ok('application: missing consents and experience refused', () => {
  const e = C.validateApplication({ name: 'T', contact: 'nope', bike: '', years: 0, role: 'x' });
  assert.ok(e.length >= 6, e.join(' | '));
});
ok('application UI collects no sensitive numbers', () => {
  assert.match(html, /Do not enter/);
  assert.doesNotMatch(html, /Social Security number.*input|id="app-ssn"/);
});
ok('nav gate: honest fix passes, teleport quarantined', () => {
  const a = { ts: 1000, lat: 39.0997, lon: -94.5786, accuracy: 8, speed: 12, heading: 45 };
  const b = { ts: 3000, lat: 39.0999, lon: -94.5784, accuracy: 8, speed: 12, heading: 45 };
  assert.equal(C.validateFix(a, b).verdict, 'PASS');
  const spoof = { ts: 3000, lat: 39.5000, lon: -94.1000, accuracy: 5, speed: 12, heading: 45 };
  assert.equal(C.validateFix(a, spoof).verdict, 'REJECT');
});
ok('nav gate: NaN, replay and weak fixes handled', () => {
  const a = { ts: 1000, lat: 39.0997, lon: -94.5786, accuracy: 8, speed: 0, heading: 0 };
  assert.equal(C.validateFix(a, { ...a, ts: 2000, lat: NaN }).verdict, 'REJECT');
  assert.equal(C.validateFix(a, { ...a }).verdict, 'REJECT');
  assert.equal(C.validateFix(a, { ...a, ts: 2000, accuracy: 120 }).verdict, 'DEGRADED');
});
ok('dead reckoning: projects forward, uncertainty grows, safe hold', () => {
  const fix = { ts: 0, lat: 39.0997, lon: -94.5786, accuracy: 8, speed: 15, heading: 45 };
  const est = C.deadReckon(fix, 20);
  assert.ok(est.lat > fix.lat && est.lon > fix.lon);
  assert.ok(est.uncertaintyM > 50);
  assert.equal(C.deadReckon(fix, 90).mode, 'SAFE_HOLD');
});
ok('GPS pinpoint map: draggable pin, route, locate-me, rider marker', () => {
  assert.match(html, /leaflet@1\.9\.4/);
  assert.match(html, /tile\.openstreetmap\.org/);
  assert.match(html, /draggable:true/);
  assert.match(html, /function locateMe/);
  assert.match(html, /function setPickupPin/);
  assert.match(html, /showRiderOnMap/);
  assert.match(html, /OpenStreetMap contributors/);
});
ok('geofencing: inside downtown zone, outside plaza zone', () => {
  const checks = C.geofenceCheck(39.0997, -94.5786);
  assert.equal(checks.find(z => z.id === 'downtown').inside, true);
  assert.equal(checks.find(z => z.id === 'plaza').inside, false);
});
ok('courier plan: valid plan passes, past pickup refused', () => {
  const now = Date.parse('2026-12-19T12:00:00');
  const plan = { fromId:'downtown', toId:'plaza',
    pickupAt:'2026-12-19T13:00', deliverBy:'2026-12-19T15:00',
    contents:'Filings', weightLb:2, contact:'Front desk', geofenceM:200 };
  assert.deepEqual(C.validateCourierPlan(plan, now), []);
  assert.match(C.validateCourierPlan({ ...plan, pickupAt:'2026-12-19T10:00' }, now).join(' '),
    /in the past/);
  assert.match(C.validateCourierPlan({ ...plan, deliverBy:'2026-12-19T12:30' }, now).join(' '),
    /after pickup/);
});
ok('rider profile validation + customer preview present', () => {
  assert.deepEqual(C.validateProfile({ name:'Marcus T.', bike:'Rebel 1100', bio:'Smooth.' }), []);
  assert.ok(C.validateProfile({ name:'', bike:'' }).length >= 2);
  assert.match(html, /profile-photo-input/);
  assert.match(html, /Customer preview/);
});
ok('admin screen + Cash App Pay prepared, checkout gated', () => {
  assert.match(html, /Frogger Admin/);
  assert.match(html, /Cash App Pay/);
  assert.ok(C.PAYMENT_METHODS.some(m => m.id === 'cashapp' && m.via === 'Stripe'));
  assert.match(html, /Checkout opens after the Stripe test gate/);
});
ok('platform collects on rides AND deliveries (25% + booking fee)', () => {
  const ride = C.priceRide('hop', 6, 15);
  const drop = C.priceDelivery('M', false, 6, 15);
  for (const p of [ride, drop]) {
    assert.ok(Math.abs(p.riderEarns + p.commission - (p.total - p.bookingFee)) < 0.02);
    assert.equal(p.platformTotal, Math.round((p.commission + p.bookingFee) * 100) / 100);
    assert.ok(p.effectiveRate > 0.25 && p.effectiveRate < 0.45);
  }
  assert.equal(C.PLATFORM_COMMISSION, 0.25);
});
ok('density gates: expansion locked until all pass', () => {
  const locked = C.expansionReadiness({ avgPickupMin: NaN, onlineRiders: 1, weeklyTrips: 3, acceptanceRate: NaN });
  assert.equal(locked.ready, false);
  const ready = C.expansionReadiness({ avgPickupMin: 8, onlineRiders: 8, weeklyTrips: 200, acceptanceRate: 0.9 });
  assert.equal(ready.ready, true);
  assert.ok(C.BUSINESS_TEMPLATES.length >= 4);
  assert.match(html, /Business routes — repeat money/);
  assert.match(html, /Why riders choose Frogger/);
});
ok('pin: always 4 digits', () => {
  assert.equal(C.makePin(() => 0), '0000');
  assert.equal(C.makePin(() => 0.99999), '9999');
});

console.log(`\n${passed}/${passed} tests passed`);
