#!/usr/bin/env python3
"""Tests for the hardened A-PNT core. Run: python3 apnt/test_apnt_nav.py"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apnt_nav import (  # noqa: E402
    AntiSpoofFirewall, FlightRecorder, GnssPacket, ImuPacket, NavMode,
    NavigationEKF, TacticalAdvisor, run_simulation,
)

ORIGIN = (39.0997, -94.5786)
T0 = 1_700_000_000.0
passed = 0


def ok(name, fn):
    global passed
    fn()
    passed += 1
    print("ok -", name)


def fresh():
    ekf = NavigationEKF(*ORIGIN, start_ts=T0)
    return ekf, AntiSpoofFirewall()


def nominal(ts=T0 + 1, lat=39.0998, lon=-94.5785, hdop=1.1, cn0=43.0, speed=15.0):
    return GnssPacket(ts, lat, lon, 250.0, speed, 45.0, hdop, cn0)


ok("nominal fix passes and fuses", lambda: (
    (lambda ekf, fw: (
        fw.validate(nominal(), ekf.state(NavMode.DEAD_RECKONING, 0))[0] == "PASS"
        or (_ for _ in ()).throw(AssertionError("expected PASS"))
    ))(*fresh())
))


def teleport_rejected():
    ekf, fw = fresh()
    assert fw.validate(nominal(), ekf.state(NavMode.DEAD_RECKONING, 0))[0] == "PASS"
    verdict, score, reason = fw.validate(
        nominal(T0 + 2, 39.5000, -94.1000, cn0=58.0), ekf.state(NavMode.DEAD_RECKONING, 0))
    assert verdict == "REJECT" and score >= 0.6, (verdict, score, reason)


ok("teleport + RF spike quarantined", teleport_rejected)


def degraded_not_spoof():
    ekf, fw = fresh()
    verdict, _, _ = fw.validate(nominal(hdop=6.0), ekf.state(NavMode.DEAD_RECKONING, 0))
    assert verdict == "DEGRADED"


ok("poor HDOP is degraded, not called a spoof", degraded_not_spoof)


def nan_rejected():
    ekf, fw = fresh()
    verdict, _, _ = fw.validate(nominal(lat=float("nan")),
                                ekf.state(NavMode.DEAD_RECKONING, 0))
    assert verdict == "REJECT"


ok("NaN fix rejected (comparisons alone would pass it)", nan_rejected)


def replay_rejected():
    ekf, fw = fresh()
    assert fw.validate(nominal(), ekf.state(NavMode.DEAD_RECKONING, 0))[0] == "PASS"
    verdict, _, reason = fw.validate(nominal(), ekf.state(NavMode.DEAD_RECKONING, 0))
    assert verdict == "REJECT" and "timestamp" in reason


ok("replayed/out-of-order timestamp rejected", replay_rejected)


def dead_reckoning_moves_and_uncertainty_grows():
    ekf, _ = fresh()
    ekf.update_gnss(nominal())
    before = ekf.state(NavMode.NOMINAL, 0)
    for i in range(2, 7):
        ekf.predict(ImuPacket(T0 + i, 0.0, 0.0, 0.0))
    after = ekf.state(NavMode.DEAD_RECKONING, 0)
    assert after.lat > before.lat and after.lon > before.lon  # NE at 45 deg
    assert after.uncertainty_radius_m > before.uncertainty_radius_m


ok("dead reckoning propagates, uncertainty grows", dead_reckoning_moves_and_uncertainty_grows)


def stale_packet_capped():
    ekf, _ = fresh()
    dt = ekf.predict(ImuPacket(T0 + 3600, 10.0, 0.0, 0.0))
    assert dt == 5.0
    assert math.hypot(ekf.x[2], ekf.x[3]) <= 90.0


ok("stale IMU packet propagation capped, speed ceiling held", stale_packet_capped)


def chain_verifies_and_tamper_fails():
    rec = run_simulation()
    assert rec.verify() is True
    rec.chain[1]["event"] = "tampered"
    assert rec.verify() is False


ok("hash chain verifies; tampering breaks it", chain_verifies_and_tamper_fails)


def advisor_gate():
    ekf, _ = fresh()
    advisor = TacticalAdvisor()
    state = ekf.state(NavMode.SPOOF_QUARANTINE, 0.9)
    gated = advisor._gate({"action": "CONTINUE", "risk_level": "LOW",
                           "rationale": "trust me"}, state)
    assert gated["action"] == "HOLD" and gated["risk_level"] == "HIGH"
    junk = advisor._gate({"action": "FLY", "risk_level": "WHATEVER"}, state)
    assert junk["action"] == "HOLD" and junk["risk_level"] == "HIGH"
    fallback = advisor.evaluate(state, (39.1150, -94.5600), fuel_pct=82.0)
    assert fallback["action"] == "HOLD"


ok("advisor cannot override quarantine; junk schema gated to HOLD", advisor_gate)

print(f"\n{passed}/{passed} tests passed")
