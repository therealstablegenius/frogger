# Howard's React FroggerApp spec (pasted 2026-12-18)

React + TypeScript + Tailwind + lucide-react component. Key spec points, integrated into the PWA v0.2:

- Customer/Rider role switch in the header.
- Map area with live status line ("Mapbox GL Live Grid" placeholder).
- Ride = "Hop On", delivery = "Express Drop"; riders called pilots (rides) and couriers (deliveries).
- Free-text pickup / drop-off, package notes, max 30 lbs.
- DOT-approved spare helmet provided by the rider.
- Rider console power button; Wake Lock screen hold while online; live GPS watchPosition broadcast while online (Supabase riders table in his sketch).
- Flat button prices in his sketch: ride $8.50, courier drop $6.00 — Howard ruled 2026-12-18: distance pricing with 75% rider share shown stays; flat prices not adopted.

Fixes applied in integration (bugs/gaps in the sketch): Wake Lock re-engages after app switch and reports unsupported browsers; GPS shows permission errors, stops cleanly when offline, and is not logged or sent anywhere until a dispatch backend exists; empty pickup/drop-off gives visible validation instead of silently doing nothing; safety acks, PIN, pricing breakdown and trip lifecycle from v0.1 retained.
