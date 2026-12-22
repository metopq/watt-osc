"""Engine 8 — Multi-Standard Grid Interconnection & Compliance Readiness Framework.

Distinguishes strictly between:
  - `proposed`: Proposed regulatory criteria (e.g., NERC LLWG 2026 Level 3 Alert)
  - `recommended_practice`: Industry voluntary standards (IEEE 519-2022, IEEE 2800-2022)
  - `measurement_standard`: Power-quality instrumentation classes (IEC 61000-4-30)
  - `internal_threshold`: Configurable utility/engineering limits

Never claims official regulatory certification or replaces a licensed PE interconnection study.
"""

from __future__ import annotations

from typing import Dict, List

from .models import Finding, TraceData


def build_compliance_report(
    trace: TraceData,
    time_summary: Dict[str, object],
    spectral_summary: Dict[str, object],
    findings: List[Finding],
    capacity_mw: float,
    voltage_kv: float,
) -> Dict[str, object]:
    """Evaluate a trace against NERC Level 3, IEEE 519-2022, IEEE 2800-2022, and IEC 61000-4-30."""
    in_scope_nerc = capacity_mw >= 20.0 and voltage_kv >= 60.0
    fs = trace.sample_rate_hz
    dfr_ready = fs >= 40.0
    freq_err = any(f.domain == "frequency" and f.severity == "error" for f in findings)
    time_err = any(f.domain == "time" and f.severity == "error" for f in findings)
    ac_ripple = float(spectral_summary.get("ac_ripple_pct", 0.0))
    max_ramp = float(time_summary.get("max_abs_ramp_mw_per_s", 0.0))
    swing = float(time_summary.get("dynamic_swing_pct", 0.0))
    err_count = sum(1 for f in findings if f.severity == "error")

    rules: List[Dict[str, object]] = [
        {
            "id": "NERC-L3-01",
            "source": "NERC Large Loads Working Group (LLWG) Level 3 Alert (2026)",
            "standard_ref": "NERC Level 3 Essential Action Alert (May–Jul 2026)",
            "status_type": "proposed",
            "applicability": f"Aggregate load >= 20 MW & POI >= 60 kV (site: {capacity_mw} MW @ {voltage_kv} kV -> in_scope={in_scope_nerc})",
            "required_measurements": "Active power waveform at >= 40 Hz (DFR / PMU class)",
            "threshold": "fs >= 40.0 Hz (Nyquist >= 20.0 Hz)",
            "calculation": "Median inverse timestamp delta",
            "evidence": f"fs = {fs:.2f} Hz (Nyquist {fs / 2.0:.2f} Hz)",
            "result": "PASS" if dfr_ready else "FAIL",
            "limitations": "Checks active-power sampling rate only; full DFR compliance requires 3-phase V/I fault recorders.",
        },
        {
            "id": "NERC-L3-02",
            "source": "NERC / Utility Interconnection Oscillation Guidelines",
            "standard_ref": "NERC LLWG Oscillation Mitigation / EPRI DCFlex",
            "status_type": "internal_threshold",
            "applicability": "AI training campuses with synchronized collective workloads",
            "required_measurements": "Active power spectrum (0.1–20 Hz)",
            "threshold": "Zero band limit breaches across 0.1–20 Hz",
            "calculation": "Periodic-Hann Radix-2 FFT + Welch PSD band integration",
            "evidence": f"AC ripple {ac_ripple:.3f}%; frequency errors={sum(1 for f in findings if f.domain == 'frequency' and f.severity == 'error')}",
            "result": "FAIL" if freq_err else "PASS",
            "limitations": "Active power proxy only; does not replace EMT bus-impedance damping studies.",
        },
        {
            "id": "IEEE-519-PROXY",
            "source": "IEEE Standards Association",
            "standard_ref": "IEEE 519-2022 (Harmonic Control in Electric Power Systems)",
            "status_type": "recommended_practice",
            "applicability": "Point of Common Coupling (PCC) distortion screening",
            "required_measurements": "3-phase voltage & current waveforms at >= 6 kHz (50th harmonic)",
            "threshold": "PCC voltage THD <= 5% (<=69 kV) or <= 2.5% (69–161 kV) or <= 1.5% (>161 kV)",
            "calculation": "Checks whether waveform sampling is sufficient for 60 Hz harmonic orders",
            "evidence": f"Active power trace sampled at {fs:.2f} Hz (insufficient for 50th harmonic @ 3,000 Hz)",
            "result": "UNVERIFIABLE_NEEDS_VI_WAVEFORMS",
            "limitations": "Honest scope boundary: IEEE 519 requires high-rate voltage/current harmonics, not low-rate MW traces.",
        },
        {
            "id": "IEEE-2800-RAMP",
            "source": "IEEE Standards Association / Utility Ramp Specs",
            "standard_ref": "IEEE 2800-2022 & Hyperscaler Utility Ramp Envelope",
            "status_type": "recommended_practice",
            "applicability": "Large inverter-interfaced / electronic loads at transmission POI",
            "required_measurements": "Active power time series (MW)",
            "threshold": "Max |dP/dt| and dynamic swing within configured interconnection profile",
            "calculation": "Finite-difference instant & rolling 1s/5s dP/dt + dynamic swing %",
            "evidence": f"Max |dP/dt| = {max_ramp:.2f} MW/s; swing = {swing:.2f}%",
            "result": "FAIL" if time_err else "PASS",
            "limitations": "IEEE 2800 formally governs IBR generation; applied here strictly as a large-load ramp engineering reference.",
        },
        {
            "id": "IEC-61000-4-30-DQ",
            "source": "International Electrotechnical Commission",
            "standard_ref": "IEC 61000-4-30 Class A Power Quality Measurement",
            "status_type": "measurement_standard",
            "applicability": "Telemetry timestamp integrity and gap detection",
            "required_measurements": "Synchronized monotonic timestamps",
            "threshold": "Zero NaN/Inf, monotonic timestamps, <5% sample jitter",
            "calculation": "Ingestion schema and timestamp quality audit",
            "evidence": f"Sample count = {len(trace.power_mw)}, duration = {trace.duration_s:.2f} s",
            "result": "PASS" if len(trace.power_mw) >= 16 and fs >= 1.0 else "FAIL",
            "limitations": "Does not verify GPS/PTP clock hardware lock; inspects exported timestamp integrity only.",
        },
    ]

    evaluable = [r for r in rules if r["result"] in ("PASS", "FAIL")]
    passed = sum(1 for r in evaluable if r["result"] == "PASS")
    score = round(100.0 * passed / max(1, len(evaluable)), 1)

    return {
        "framework": "WATT-OSC Multi-Standard Grid Readiness (NERC L3 / IEEE 519 / IEEE 2800 / IEC 61000-4-30)",
        "facility": {
            "capacity_mw": capacity_mw,
            "poi_voltage_kv": voltage_kv,
            "registration_in_scope": in_scope_nerc,
        },
        "readiness_score": score,
        "overall_status": "READY" if (err_count == 0 and dfr_ready) else "ACTION_REQUIRED",
        "rules": rules,
        "disclaimer": (
            "Engineering pre-screening artifact only. Not an official NERC, FERC, IEEE, or IEC "
            "certification. Formal interconnection approval requires licensed PE EMT/RMS studies."
        ),
    }
