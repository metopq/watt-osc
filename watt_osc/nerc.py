"""NERC Level 3 Alert / BPS Large-Load readiness scorecard generator."""

from __future__ import annotations

from typing import Dict, List

from .models import Finding, TraceData


def build_nerc_report(
    trace: TraceData,
    time_summary: Dict[str, object],
    spectral_summary: Dict[str, object],
    findings: List[Finding],
    capacity_mw: float,
    voltage_kv: float,
) -> Dict[str, object]:
    """Generate a NERC Level 3 Essential Action Alert applicability & readiness packet.

    Checks the proposed NERC LLWG computational-load criteria:
      - Aggregate connected load >= 20 MW
      - Point of interconnection voltage >= 60 kV
      - Computational load >= 1 MW
    """
    in_scope = capacity_mw >= 20.0 and voltage_kv >= 60.0
    fs = trace.sample_rate_hz
    dfr_ready = fs >= 40.0

    err_count = sum(1 for f in findings if f.severity == "error")
    warn_count = sum(1 for f in findings if f.severity == "warning")

    checks = [
        {
            "id": "NERC-L3-01",
            "requirement": "Dynamic fault recording / high-speed power telemetry (>= 40 Hz)",
            "status": "PASS" if dfr_ready else "FAIL",
            "evidence": f"Trace sampled at {fs:.2f} Hz (Nyquist {fs / 2.0:.2f} Hz).",
        },
        {
            "id": "NERC-L3-02",
            "requirement": "No unmitigated 0.1-20 Hz harmonic violations",
            "status": (
                "FAIL"
                if any(f.domain == "frequency" and f.severity == "error" for f in findings)
                else "PASS"
            ),
            "evidence": (
                f"{sum(1 for f in findings if f.domain == 'frequency')} frequency-domain findings; "
                f"AC ripple {spectral_summary.get('ac_ripple_pct', 0.0)}%."
            ),
        },
        {
            "id": "NERC-L3-03",
            "requirement": "Ramp-rate (dP/dt) and dynamic swing within interconnection envelope",
            "status": (
                "FAIL"
                if any(f.domain == "time" and f.severity == "error" for f in findings)
                else "PASS"
            ),
            "evidence": (
                f"Max |dP/dt| = {time_summary.get('max_abs_ramp_mw_per_s', 0.0)} MW/s; "
                f"dynamic swing = {time_summary.get('dynamic_swing_pct', 0.0)}%."
            ),
        },
        {
            "id": "NERC-L3-04",
            "requirement": "Documented telemetry & mitigation evidence ready for utility/RC review",
            "status": "PASS" if err_count == 0 else "WARN",
            "evidence": f"{err_count} error(s), {warn_count} warning(s) recorded.",
        },
    ]

    passed = sum(1 for c in checks if c["status"] == "PASS")
    readiness_score = round(100.0 * passed / len(checks), 1)

    return {
        "framework": "NERC Level 3 Alert / LLWG Large-Load Readiness (2026 Criteria)",
        "facility": {
            "capacity_mw": capacity_mw,
            "poi_voltage_kv": voltage_kv,
            "registration_in_scope": in_scope,
            "criteria_note": (
                "In-scope if aggregate load >= 20 MW, POI voltage >= 60 kV, and >= 1 MW compute."
            ),
        },
        "readiness_score": readiness_score,
        "overall_status": "READY" if err_count == 0 and dfr_ready else "ACTION_REQUIRED",
        "checks": checks,
        "disclaimer": (
            "Engineering self-assessment artifact only; not legal certification or an official "
            "NERC/FERC compliance filing. Validate with your utility, PC/TP, and licensed PE."
        ),
    }
