"""Upgrade 4 — Executable Adversarial Red-Team & Numerical Stability Runner."""

from __future__ import annotations

import math
import tempfile
from pathlib import Path
from typing import Dict, List

from .bess import size_bess
from .discovery import optimize_spectral_phasor
from .forecasting import forecast_power
from .mcp_server import _resolve_safe_path
from .models import PROFILES, JobWaveform, TraceData
from .scheduler_patch import emit_scheduler_patch
from .spectral import analyze_spectral
from .stagger import optimize_phase_stagger
from .time_domain import analyze_time_domain


def run_adversarial_suite() -> Dict[str, object]:
    """Execute automated red-team probes across numerical, physics, graph, and security boundaries."""
    prof = PROFILES["balanced"]
    checks: List[Dict[str, object]] = []

    def _record(cid: str, name: str, passed: bool, detail: str) -> None:
        checks.append({"id": cid, "name": name, "passed": passed, "detail": detail})

    # ADV-01: Overflow resilience at 1e155
    try:
        tr = TraceData(source="ovf", timestamps_s=[0.0, 0.1, 0.2, 0.3], power_mw=[1e155, 2e155, 1e155, 2e155], sample_rate_hz=10.0)
        ts, _ = analyze_time_domain(tr, prof)
        ok = math.isfinite(float(ts["rms_mw"])) and float(ts["rms_mw"]) > 1e154
        _record("ADV-01", "float64_overflow_1e155", ok, f"rms_mw={ts['rms_mw']:.3e}")
    except Exception as exc:
        _record("ADV-01", "float64_overflow_1e155", False, f"unexpected {type(exc).__name__}: {exc}")

    # ADV-02: NaN rejection in BESS & spectral
    tr_nan = TraceData(source="nan", timestamps_s=[0.0, 0.1, 0.2, 0.3], power_mw=[100.0, float("nan"), 105.0, 95.0], sample_rate_hz=10.0)
    rejected = 0
    for fn in (lambda: analyze_time_domain(tr_nan, prof), lambda: analyze_spectral(tr_nan, prof), lambda: size_bess(tr_nan)):
        try:
            fn()
        except ValueError:
            rejected += 1
    _record("ADV-02", "nan_rejection_core_engines", rejected == 3, f"{rejected}/3 engines rejected NaN")

    # ADV-03: Invalid BESS physics rejected
    tr_ok = TraceData(source="ok", timestamps_s=[0.0, 0.1, 0.2, 0.3], power_mw=[100.0, 110.0, 90.0, 100.0], sample_rate_hz=10.0)
    bess_rej = 0
    for kw in ({"target_ramp_mw_per_s": -5.0}, {"round_trip_efficiency": 0.0}, {"usable_soc_window": 1.5}):
        try:
            size_bess(tr_ok, **kw)
        except ValueError:
            bess_rej += 1
    _record("ADV-03", "invalid_bess_physics_rejected", bess_rej == 3, f"{bess_rej}/3 invalid param sets rejected")

    # ADV-04: Non-positive sample rate rejected
    try:
        analyze_spectral(TraceData(source="neg", timestamps_s=[0.0, 0.1, 0.2, 0.3], power_mw=[100.0, 105.0, 95.0, 100.0], sample_rate_hz=-10.0), prof)
        _record("ADV-04", "negative_sample_rate_rejected", False, "failed to raise ValueError")
    except ValueError:
        _record("ADV-04", "negative_sample_rate_rejected", True, "raised ValueError")

    # ADV-05: Cyclic dependency DAG rejected
    jobs = [JobWaveform("A", [10.0, 20.0, 10.0, 20.0], 1.0), JobWaveform("B", [10.0, 20.0, 10.0, 20.0], 1.0)]
    cyc_rej = 0
    for fn in (
        lambda: optimize_phase_stagger(jobs, 10.0, dependencies={"A": "B", "B": "A"}),
        lambda: optimize_spectral_phasor(jobs, 10.0, dependencies={"A": "B", "B": "A"}),
    ):
        try:
            fn()
        except ValueError:
            cyc_rej += 1
    _record("ADV-05", "cyclic_dependency_dag_rejected", cyc_rej == 2, f"{cyc_rej}/2 optimizers rejected cycle")

    # ADV-06: Shell/YAML injection rejected
    try:
        emit_scheduler_patch([{"job_id": "bad; rm -rf /", "shift_s": 1.0}], fmt="slurm")
        _record("ADV-06", "scheduler_injection_rejected", False, "failed to reject shell metacharacters")
    except ValueError:
        _record("ADV-06", "scheduler_injection_rejected", True, "rejected shell metacharacters")

    # ADV-07: MCP path traversal blocked
    with tempfile.TemporaryDirectory() as tmp:
        try:
            _resolve_safe_path("/etc/passwd", allowed_root=Path(tmp))
            _record("ADV-07", "mcp_path_traversal_blocked", False, "failed to block /etc/passwd")
        except PermissionError:
            _record("ADV-07", "mcp_path_traversal_blocked", True, "blocked with PermissionError")

    passed = sum(1 for c in checks if c["passed"])
    return {
        "total_checks": len(checks),
        "passed_checks": passed,
        "failed_checks": len(checks) - passed,
        "all_passed": passed == len(checks),
        "checks": checks,
    }
