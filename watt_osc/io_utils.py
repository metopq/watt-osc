"""CSV/JSON trace loaders, profile loaders, and risk-score helpers."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Dict, List, Tuple

from .models import (
    DEFAULT_BANDS_BALANCED,
    Finding,
    FrequencyBand,
    JobWaveform,
    LimitProfile,
    PROFILES,
    TraceData,
)


def _infer_sample_rate(timestamps_s: List[float]) -> float:
    if len(timestamps_s) < 2:
        return 1.0
    deltas = [
        timestamps_s[i] - timestamps_s[i - 1]
        for i in range(1, len(timestamps_s))
        if timestamps_s[i] > timestamps_s[i - 1]
    ]
    if not deltas:
        return 1.0
    deltas.sort()
    median_dt = deltas[len(deltas) // 2]
    return 1.0 / median_dt if median_dt > 0 else 1.0


def load_trace(path: str | Path) -> TraceData:
    """Load a CSV (`timestamp_s,power_mw`) or JSON power trace."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Trace file not found: {p}")

    suffix = p.suffix.lower()
    if suffix == ".json":
        raw = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "power_mw" not in raw:
            if isinstance(raw, dict) and "jobs" in raw:
                raise ValueError(
                    f"{p} is a multi-job cluster file (contains 'jobs'), not a single-trace file with 'power_mw'. "
                    "Use 'sync-risk', 'stagger', or 'compare-mitigations', or pass a trace file with 'power_mw'."
                )
            raise ValueError(f"JSON trace {p} missing required 'power_mw' array.")
        power = [float(x) for x in raw["power_mw"]]
        fs = float(raw.get("sample_rate_hz", 0.0))
        if "timestamps_s" in raw and len(raw["timestamps_s"]) == len(power):
            ts = [float(x) for x in raw["timestamps_s"]]
            if fs <= 0:
                fs = _infer_sample_rate(ts)
        else:
            if fs <= 0:
                fs = 1.0
            ts = [i / fs for i in range(len(power))]
        return TraceData(
            timestamps_s=ts,
            power_mw=power,
            source=str(p),
            sample_rate_hz=fs,
            metadata=raw.get("metadata", {}),
        )

    # CSV fallback
    ts: List[float] = []
    power: List[float] = []
    with p.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError(f"CSV trace has no header: {p}")
        fields = [f.strip().lower() for f in reader.fieldnames]
        ts_col = next(
            (reader.fieldnames[i] for i, f in enumerate(fields) if "time" in f or f == "t" or f == "ts"),
            reader.fieldnames[0],
        )
        pw_col = next(
            (reader.fieldnames[i] for i, f in enumerate(fields) if "power" in f or "mw" in f or "watt" in f),
            reader.fieldnames[1] if len(reader.fieldnames) > 1 else reader.fieldnames[0],
        )
        is_watts = "watt" in pw_col.lower() and "mw" not in pw_col.lower()
        for row in reader:
            t_val = float(row[ts_col])
            p_val = float(row[pw_col])
            if is_watts:
                p_val /= 1_000_000.0
            ts.append(t_val)
            power.append(p_val)

    fs = _infer_sample_rate(ts)
    return TraceData(timestamps_s=ts, power_mw=power, source=str(p), sample_rate_hz=fs)


def save_trace_csv(trace: TraceData, path: str | Path) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["timestamp_s", "power_mw"])
        for t_val, p_val in zip(trace.timestamps_s, trace.power_mw):
            writer.writerow([f"{t_val:.6f}", f"{p_val:.4f}"])


def load_jobs(path: str | Path) -> Tuple[List[JobWaveform], float]:
    """Load multi-job JSON specification for phase-desynchronization optimization."""
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    fs = float(raw.get("sample_rate_hz", 25.0))
    jobs: List[JobWaveform] = []
    for item in raw.get("jobs", []):
        jobs.append(
            JobWaveform(
                job_id=str(item["job_id"]),
                power_mw=[float(x) for x in item["power_mw"]],
                priority=int(item.get("priority", 1)),
                max_shift_s=float(item.get("max_shift_s", 5.0)),
                rack_group=str(item.get("rack_group", "default")),
            )
        )
    return jobs, fs


def load_profile(name_or_path: str) -> LimitProfile:
    """Resolve a built-in profile name or custom JSON profile file."""
    key = name_or_path.strip().lower()
    if key in PROFILES:
        return PROFILES[key]

    p = Path(name_or_path)
    if not p.exists():
        raise ValueError(
            f"Unknown profile '{name_or_path}'. Built-ins: {', '.join(sorted(PROFILES))}"
        )
    raw = json.loads(p.read_text(encoding="utf-8"))
    bands_raw = raw.get("bands")
    if bands_raw:
        bands = tuple(
            FrequencyBand(
                name=str(b["name"]),
                rule_id=str(b.get("rule_id", "WOSC-FC")),
                f_low_hz=float(b["f_low_hz"]),
                f_high_hz=float(b["f_high_hz"]),
                max_amplitude_pct=float(b["max_amplitude_pct"]),
                severity=str(b.get("severity", "error")),
                rationale=str(b.get("rationale", "Custom utility oscillation band.")),
            )
            for b in bands_raw
        )
    else:
        bands = DEFAULT_BANDS_BALANCED

    return LimitProfile(
        name=str(raw.get("name", p.stem)),
        max_ramp_mw_per_s=float(raw.get("max_ramp_mw_per_s", 5.0)),
        max_dynamic_swing_pct=float(raw.get("max_dynamic_swing_pct", 20.0)),
        max_crest_factor=float(raw.get("max_crest_factor", 1.22)),
        max_step_spike_pct=float(raw.get("max_step_spike_pct", 10.0)),
        bands=bands,
        description=str(raw.get("description", "Custom utility interconnection profile.")),
    )


def compute_risk_score(findings: List[Finding]) -> int:
    """Deterministic 0-100 risk score weighted by finding severity."""
    score = 0
    for f in findings:
        if f.severity == "error":
            score += 22
        elif f.severity == "warning":
            score += 10
        else:
            score += 3
    return min(100, score)
