#!/usr/bin/env python3
"""
Frogger A-PNT navigation core — hardened from Howard's 2026-12-18 spec.

Deterministic multi-sensor fusion: anti-spoof/physics firewall -> EKF
dead-reckoning -> SHA-256 hash-chained flight recorder -> bounded advisory
layer (deterministic fallback; optional local Ollama, read-only telemetry,
schema-gated proposals, never in the guidance loop).

Pure standard library. Simulation/bench only: no hardware, no certification,
no military-grade claim. A phone browser cannot supply HDOP or C/N0, so the
RF checks here only run where a real GNSS receiver feeds this engine
(e.g. u-blox over serial on a Pi); the PWA port runs the physics gate only.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
import urllib.request
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

EARTH_RADIUS_M = 6378137.0
MAX_ACCEL_MPS2 = 15.0          # ~1.5 g physical plausibility bound
MAX_SPEED_MPS = 90.0           # ~200 mph hard ceiling
MAX_HDOP = 2.5
CN0_ANOMALY_DBHZ = 12.0
MAX_PREDICT_DT_S = 5.0         # never propagate a stale packet unbounded
SAFE_HOLD_UNCERTAINTY_M = 100.0


class NavMode(Enum):
    NOMINAL = "NOMINAL_GNSS_INS"
    DEAD_RECKONING = "DEAD_RECKONING_INS_ONLY"
    DEGRADED = "GNSS_DEGRADED_INS_PRIMARY"
    SPOOF_QUARANTINE = "SPOOF_DETECTED_GNSS_REJECTED"
    SAFE_HOLD = "CRITICAL_DEGRADATION_HOLD"


@dataclass(frozen=True)
class GnssPacket:
    timestamp: float
    lat: float
    lon: float
    alt_m: float
    speed_mps: float
    heading_deg: float
    hdop: float
    cn0_dbhz: float


@dataclass(frozen=True)
class ImuPacket:
    timestamp: float
    accel_north_mps2: float
    accel_east_mps2: float
    yaw_rate_dps: float


@dataclass
class NavState:
    timestamp: float
    lat: float
    lon: float
    vel_north_mps: float
    vel_east_mps: float
    heading_deg: float
    mode: NavMode
    uncertainty_radius_m: float
    spoof_score: float


# ---------------------------------------------------------------- geodesy
def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def latlon_to_ne(lat0: float, lon0: float, lat: float, lon: float) -> Tuple[float, float]:
    north = math.radians(lat - lat0) * EARTH_RADIUS_M
    east = math.radians(lon - lon0) * EARTH_RADIUS_M * math.cos(math.radians(lat0))
    return north, east


def ne_to_latlon(lat0: float, lon0: float, north: float, east: float) -> Tuple[float, float]:
    lat = lat0 + math.degrees(north / EARTH_RADIUS_M)
    lon = lon0 + math.degrees(east / (EARTH_RADIUS_M * math.cos(math.radians(lat0))))
    return lat, lon


def _finite(*values: float) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v) for v in values)


# ------------------------------------------------------------- anti-spoof
class AntiSpoofFirewall:
    """Verdicts: PASS (fuse), DEGRADED (geometry poor, INS primary, not an
    attack claim), REJECT (physics/RF violation, quarantine the fix)."""

    def __init__(self) -> None:
        self.last_valid: Optional[GnssPacket] = None
        self.baseline_cn0 = 42.0
        self.last_seen_ts = -math.inf

    def validate(self, pkt: GnssPacket, state: NavState) -> Tuple[str, float, str]:
        if not _finite(pkt.timestamp, pkt.lat, pkt.lon, pkt.speed_mps,
                       pkt.heading_deg, pkt.hdop, pkt.cn0_dbhz):
            return "REJECT", 1.0, "Non-finite GNSS field"
        if not (-90.0 <= pkt.lat <= 90.0 and -180.0 <= pkt.lon <= 180.0):
            return "REJECT", 1.0, "Lat/lon out of range"
        if pkt.timestamp <= self.last_seen_ts:
            return "REJECT", 0.8, "Out-of-order or replayed timestamp"
        self.last_seen_ts = pkt.timestamp
        if pkt.speed_mps < 0 or pkt.speed_mps > MAX_SPEED_MPS:
            return "REJECT", 0.9, f"Reported speed implausible ({pkt.speed_mps:.1f} m/s)"
        if pkt.hdop <= 0 or pkt.hdop > MAX_HDOP:
            return "DEGRADED", 0.4, f"Degraded HDOP ({pkt.hdop})"

        risk, reasons = 0.0, []
        if abs(pkt.cn0_dbhz - self.baseline_cn0) > CN0_ANOMALY_DBHZ:
            risk += 0.5
            reasons.append(f"C/N0 RF anomaly ({pkt.cn0_dbhz} dB-Hz)")

        if self.last_valid is not None:
            dt = pkt.timestamp - self.last_valid.timestamp
            if dt > 0:
                dist = haversine_m(self.last_valid.lat, self.last_valid.lon, pkt.lat, pkt.lon)
                # Allow for fix uncertainty so honest jitter is not a "teleport".
                slack_m = 30.0
                implied_speed = max(0.0, dist - slack_m) / dt
                if implied_speed > MAX_SPEED_MPS:
                    risk += 0.8
                    reasons.append(f"Kinematic velocity violation ({implied_speed:.1f} m/s)")
                implied_accel = abs(pkt.speed_mps - self.last_valid.speed_mps) / dt
                if implied_accel > MAX_ACCEL_MPS2 and dt >= 0.5:
                    risk += 0.6
                    reasons.append(f"Kinematic acceleration violation ({implied_accel:.1f} m/s^2)")

        divergence = haversine_m(state.lat, state.lon, pkt.lat, pkt.lon)
        gate_m = max(50.0, 4.0 * state.uncertainty_radius_m)
        if divergence > gate_m:
            risk += 0.7
            reasons.append(f"INS/GNSS divergence ({divergence:.1f} m > gate {gate_m:.1f} m)")

        if risk >= 0.6:
            return "REJECT", min(risk, 1.0), "; ".join(reasons)
        self.last_valid = pkt
        self.baseline_cn0 = 0.9 * self.baseline_cn0 + 0.1 * pkt.cn0_dbhz
        return "PASS", risk, "PASS"


# ------------------------------------------------------------------- EKF
def _mat_mul(a: List[List[float]], b: List[List[float]]) -> List[List[float]]:
    return [[sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))]
            for i in range(len(a))]


def _transpose(a: List[List[float]]) -> List[List[float]]:
    return [list(row) for row in zip(*a)]


def _inv(a: List[List[float]]) -> List[List[float]]:
    n = len(a)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[piv][col]) < 1e-12:
            raise ValueError("singular matrix")
        aug[col], aug[piv] = aug[piv], aug[col]
        d = aug[col][col]
        aug[col] = [v / d for v in aug[col]]
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                f = aug[r][col]
                aug[r] = [v - f * w for v, w in zip(aug[r], aug[col])]
    return [row[n:] for row in aug]


class NavigationEKF:
    """State x = [north_m, east_m, vel_north, vel_east] relative to origin."""

    def __init__(self, origin_lat: float, origin_lon: float, start_ts: float) -> None:
        self.origin_lat, self.origin_lon = origin_lat, origin_lon
        self.x = [0.0, 0.0, 0.0, 0.0]
        self.P = [[5.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
        self.heading_deg = 0.0
        self.last_ts = start_ts

    def predict(self, imu: ImuPacket) -> float:
        if not _finite(imu.timestamp, imu.accel_north_mps2, imu.accel_east_mps2, imu.yaw_rate_dps):
            return 0.0
        dt = min(max(imu.timestamp - self.last_ts, 0.0), MAX_PREDICT_DT_S)
        self.last_ts = max(self.last_ts, imu.timestamp)
        if dt == 0.0:
            return dt
        an = max(-MAX_ACCEL_MPS2, min(MAX_ACCEL_MPS2, imu.accel_north_mps2))
        ae = max(-MAX_ACCEL_MPS2, min(MAX_ACCEL_MPS2, imu.accel_east_mps2))
        self.x[0] += self.x[2] * dt + 0.5 * an * dt * dt
        self.x[1] += self.x[3] * dt + 0.5 * ae * dt * dt
        self.x[2] += an * dt
        self.x[3] += ae * dt
        speed = math.hypot(self.x[2], self.x[3])
        if speed > MAX_SPEED_MPS:
            scale = MAX_SPEED_MPS / speed
            self.x[2] *= scale
            self.x[3] *= scale
        F = [[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, 1, 0], [0, 0, 0, 1]]
        Q = [[0.1 * dt if i == j and i < 2 else 0.5 * dt if i == j else 0.0
              for j in range(4)] for i in range(4)]
        FP = _mat_mul(F, self.P)
        self.P = [[v + Q[i][j] for j, v in enumerate(row)]
                  for i, row in enumerate(_mat_mul(FP, _transpose(F)))]
        self.heading_deg = (self.heading_deg + imu.yaw_rate_dps * dt) % 360.0
        return dt

    def update_gnss(self, gnss: GnssPacket) -> None:
        north, east = latlon_to_ne(self.origin_lat, self.origin_lon, gnss.lat, gnss.lon)
        rad = math.radians(gnss.heading_deg)
        z = [north, east, gnss.speed_mps * math.cos(rad), gnss.speed_mps * math.sin(rad)]
        pos_var = (gnss.hdop * 2.5) ** 2       # variance, not sigma
        R = [[pos_var if i == j and i < 2 else 0.25 if i == j else 0.0
              for j in range(4)] for i in range(4)]
        S = [[self.P[i][j] + R[i][j] for j in range(4)] for i in range(4)]
        K = _mat_mul(self.P, _inv(S))          # H = I
        y = [z[i] - self.x[i] for i in range(4)]
        self.x = [self.x[i] + sum(K[i][k] * y[k] for k in range(4)) for i in range(4)]
        # Joseph form keeps P symmetric positive-definite.
        I_K = [[(1.0 if i == j else 0.0) - K[i][j] for j in range(4)] for i in range(4)]
        A = _mat_mul(_mat_mul(I_K, self.P), _transpose(I_K))
        B = _mat_mul(_mat_mul(K, R), _transpose(K))
        self.P = [[A[i][j] + B[i][j] for j in range(4)] for i in range(4)]
        if gnss.speed_mps >= 1.0:              # heading is noise when parked
            self.heading_deg = gnss.heading_deg % 360.0

    def state(self, mode: NavMode, spoof_score: float) -> NavState:
        lat, lon = ne_to_latlon(self.origin_lat, self.origin_lon, self.x[0], self.x[1])
        uncertainty = math.sqrt(max(self.P[0][0], 0.0) + max(self.P[1][1], 0.0))
        if uncertainty > SAFE_HOLD_UNCERTAINTY_M and mode is NavMode.DEAD_RECKONING:
            mode = NavMode.SAFE_HOLD
        return NavState(self.last_ts, lat, lon, self.x[2], self.x[3],
                        self.heading_deg, mode, round(uncertainty, 2),
                        round(spoof_score, 2))


# --------------------------------------------------------- flight recorder
class FlightRecorder:
    def __init__(self) -> None:
        self.prev_hash = "0" * 64
        self.chain: List[Dict[str, Any]] = []

    @staticmethod
    def _hash(payload: Dict[str, Any]) -> str:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(raw).hexdigest()

    def record(self, state: NavState, event: str,
               advice: Optional[Dict[str, Any]] = None) -> str:
        payload = {"seq": len(self.chain),
                   "state": {**asdict(state), "mode": state.mode.value},
                   "event": event, "ai_advice": advice, "prev_hash": self.prev_hash}
        payload["hash"] = self._hash(payload)
        self.prev_hash = payload["hash"]
        self.chain.append(payload)
        return payload["hash"]

    def verify(self) -> bool:
        prev = "0" * 64
        for entry in self.chain:
            if entry.get("prev_hash") != prev:
                return False
            body = {k: v for k, v in entry.items() if k != "hash"}
            if self._hash(body) != entry.get("hash"):
                return False
            prev = entry["hash"]
        return True


# ------------------------------------------------------------ AI advisor
class TacticalAdvisor:
    """Advisory only. Read-only telemetry in, schema-gated proposal out.
    Call off the guidance loop; the deterministic fallback is the default."""

    ACTIONS = {"CONTINUE", "REROUTE", "HOLD"}
    RISKS = {"LOW", "MED", "HIGH"}

    def __init__(self, ollama_url: Optional[str] = None, model: str = "llama3.2") -> None:
        self.ollama_url = ollama_url
        self.model = model

    def evaluate(self, state: NavState, waypoint: Tuple[float, float],
                 fuel_pct: float) -> Dict[str, Any]:
        dist = haversine_m(state.lat, state.lon, waypoint[0], waypoint[1])
        if self.ollama_url:
            try:
                return self._gate(self._ask_ollama(state, dist, fuel_pct), state)
            except Exception:
                pass  # fall through to deterministic advice, never block
        return self._fallback(state, dist, fuel_pct)

    def _ask_ollama(self, state: NavState, dist: float, fuel_pct: float) -> Dict[str, Any]:
        prompt = (
            "You are an air-gapped tactical navigation advisor. Output ONLY JSON with keys "
            "'action' (CONTINUE|REROUTE|HOLD), 'risk_level' (LOW|MED|HIGH), "
            "'rationale' (max 15 words). Telemetry: "
            f"Mode={state.mode.value}, Uncertainty={state.uncertainty_radius_m}m, "
            f"SpoofScore={state.spoof_score}, DistToTarget={dist:.0f}m, Fuel={fuel_pct}%."
        )
        data = json.dumps({"model": self.model, "prompt": prompt,
                           "format": "json", "stream": False}).encode()
        req = urllib.request.Request(self.ollama_url, data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            result = json.loads(resp.read().decode())
        return json.loads(result.get("response", "{}"))

    def _gate(self, ai: Dict[str, Any], state: NavState) -> Dict[str, Any]:
        action = ai.get("action") if ai.get("action") in self.ACTIONS else "HOLD"
        risk = ai.get("risk_level") if ai.get("risk_level") in self.RISKS else "HIGH"
        if state.uncertainty_radius_m > SAFE_HOLD_UNCERTAINTY_M and action == "CONTINUE":
            action, risk = "HOLD", "HIGH"
        if state.mode is NavMode.SPOOF_QUARANTINE and action == "CONTINUE":
            action, risk = "HOLD", "HIGH"
        return {"source": "LLM_ADVISOR", "action": action, "risk_level": risk,
                "rationale": str(ai.get("rationale", "Bounded safety override"))[:100]}

    def _fallback(self, state: NavState, dist: float, fuel_pct: float) -> Dict[str, Any]:
        if state.mode is NavMode.SPOOF_QUARANTINE:
            return {"source": "DETERMINISTIC_FALLBACK", "action": "HOLD",
                    "risk_level": "HIGH",
                    "rationale": "GNSS quarantined; hold on INS, do not chase the fix."}
        if state.mode is NavMode.SAFE_HOLD:
            return {"source": "DETERMINISTIC_FALLBACK", "action": "HOLD",
                    "risk_level": "HIGH", "rationale": "Uncertainty too large; safe hold."}
        if fuel_pct < 15.0:
            return {"source": "DETERMINISTIC_FALLBACK", "action": "REROUTE",
                    "risk_level": "HIGH", "rationale": "Low fuel; divert to nearest rally point."}
        speed = max(math.hypot(state.vel_north_mps, state.vel_east_mps), 1.0)
        return {"source": "DETERMINISTIC_FALLBACK", "action": "CONTINUE",
                "risk_level": "LOW",
                "rationale": f"Nominal. {dist:.0f}m remaining (ETA {dist / speed:.0f}s)."}


# ------------------------------------------------------------------- sim
def run_simulation() -> FlightRecorder:
    origin = (39.0997, -94.5786)        # Downtown KC
    destination = (39.1150, -94.5600)
    t0 = 1_700_000_000.0
    ekf = NavigationEKF(*origin, start_ts=t0)
    firewall, recorder, advisor = AntiSpoofFirewall(), FlightRecorder(), TacticalAdvisor()
    frames = [
        ("NOMINAL_LOCK", ImuPacket(t0 + 1, 0.5, 0.5, 0.0),
         GnssPacket(t0 + 1, 39.0998, -94.5785, 250.0, 15.0, 45.0, 1.1, 43.0)),
        ("TUNNEL_BLACKOUT", ImuPacket(t0 + 2, 0.2, 0.2, 0.0), None),
        ("SPOOF_ATTACK", ImuPacket(t0 + 3, 0.1, 0.1, 0.0),
         GnssPacket(t0 + 3, 39.5000, -94.1000, 250.0, 15.0, 45.0, 1.2, 58.0)),
        ("DEGRADED_HDOP", ImuPacket(t0 + 4, 0.0, 0.0, 0.0),
         GnssPacket(t0 + 4, 39.1002, -94.5780, 250.0, 15.5, 45.0, 6.0, 42.5)),
        ("RECOVERY_LOCK", ImuPacket(t0 + 5, 0.0, 0.0, 0.0),
         GnssPacket(t0 + 5, 39.1003, -94.5779, 250.0, 15.5, 45.0, 1.0, 42.5)),
    ]
    print("=== FROGGER A-PNT NAV ENGINE (simulation) ===\n")
    for label, imu, gnss in frames:
        ekf.predict(imu)
        estimate = ekf.state(NavMode.DEAD_RECKONING, 0.0)
        if gnss is None:
            mode, score, msg = NavMode.DEAD_RECKONING, 0.0, "GNSS lost; IMU dead-reckoning"
        else:
            verdict, score, reason = firewall.validate(gnss, estimate)
            if verdict == "PASS":
                ekf.update_gnss(gnss)
                mode, msg = NavMode.NOMINAL, "GNSS verified and fused"
            elif verdict == "DEGRADED":
                mode, msg = NavMode.DEGRADED, f"GNSS degraded, INS primary: {reason}"
            else:
                mode, msg = NavMode.SPOOF_QUARANTINE, f"GNSS REJECTED: {reason}"
        final = ekf.state(mode, score)
        advice = advisor.evaluate(final, destination, fuel_pct=82.0)
        block = recorder.record(final, msg, advice)
        print(f"[{label}] {final.mode.value}")
        print(f"  Pos ({final.lat:.6f}, {final.lon:.6f})  ±{final.uncertainty_radius_m} m")
        print(f"  {msg}")
        print(f"  Advice [{advice['action']}] {advice['rationale']}")
        print(f"  Ledger {block[:16]}...\n")
    print("Chain verify:", recorder.verify())
    return recorder


if __name__ == "__main__":
    run_simulation()
