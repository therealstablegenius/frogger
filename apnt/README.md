# Frogger A-PNT Nav Engine

Howard's 2026-12-18 spec, hardened and built: anti-spoof/physics firewall,
EKF dead-reckoning, SHA-256 hash-chained flight recorder with verifier, and a
bounded advisory layer (deterministic fallback default; optional local Ollama,
read-only telemetry, schema-gated, never in the guidance loop).

- `apnt_nav.py` — pure-stdlib engine + mission simulation
  (nominal -> tunnel blackout -> spoof quarantined -> degraded HDOP -> recovery).
- `test_apnt_nav.py` — 9/9 tests.
- Browser port lives in Frogger `index.html` core (`validateFix`, `deadReckon`)
  and gates every rider GPS fix while online.

## Honest limits
- Simulation/bench only. No hardware, no certification, no military-grade claim.
- A phone browser exposes no HDOP, C/N0, or raw satellite data, so RF spoof
  detection cannot run in the PWA. The physics gate (teleport, acceleration,
  replay, divergence) and dead-reckoning do run there.
- RF checks activate when a real GNSS receiver (e.g. u-blox ZED-F9P over
  serial) and IMU (BNO085 / ICM-42688-P) feed the Python engine on a Pi —
  Ezmerelda-class hardware. That integration is future work, Howard's call.
- IMU dead-reckoning drifts; uncertainty growth and SAFE_HOLD are the honest
  answer, not false precision.
