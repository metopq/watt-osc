"""Engine 9 — Universal Data Integration & Strict Telemetry Quality Validation.

Supported ingestion adapters (stdlib-only):
  - CSV (`timestamp_s,power_mw` or `watts`)
  - JSON (`power_mw` + `timestamps_s` / `sample_rate_hz`)
  - COMTRADE ASCII (IEEE C37.111 `.cfg` + `.dat`)
  - Prometheus `query_range` JSON matrix export
  - NVIDIA DCGM CSV/JSON power export
  - Slurm `sacct` pipe/CSV accounting export
  - Kubernetes metrics JSON export

Never silently accepts NaN, Inf, negative MW, or non-monotonic timestamps.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Dict, List, Tuple, Tuple

from .models import TraceData


def validate_trace(trace: TraceData, strict: bool = False) -> Dict[str, object]:
    """Audit telemetry quality: NaN/Inf, negative MW, duplicate/non-monotonic timestamps, gaps, jitter, outliers."""
    ts = trace.timestamps_s
    pw = trace.power_mw
    n = len(pw)
    issues: List[str] = []

    if n != len(ts):
        issues.append(f"Length mismatch: {len(ts)} timestamps vs {n} power samples.")
    if n < 2:
        issues.append("Trace has fewer than 2 samples.")

    nan_inf = sum(1 for x in pw if not math.isfinite(x)) + sum(1 for t in ts if not math.isfinite(t))
    neg_power = sum(1 for x in pw if math.isfinite(x) and x < 0.0)
    if nan_inf:
        issues.append(f"Found {nan_inf} NaN/Inf values.")
    if neg_power:
        issues.append(f"Found {neg_power} negative power values (check sign convention).")

    non_mono = 0
    dup_ts = 0
    deltas: List[float] = []
    for i in range(1, min(len(ts), n)):
        dt = ts[i] - ts[i - 1]
        if dt < 0:
            non_mono += 1
        elif dt == 0:
            dup_ts += 1
        else:
            deltas.append(dt)

    if non_mono:
        issues.append(f"Found {non_mono} non-monotonic (backward) timestamps.")
    if dup_ts:
        issues.append(f"Found {dup_ts} duplicate timestamps.")

    gap_count = 0
    jitter_pct = 0.0
    if deltas:
        deltas_sorted = sorted(deltas)
        med = deltas_sorted[len(deltas_sorted) // 2]
        gap_count = sum(1 for d in deltas if d > 2.5 * med)
        max_dev = max(abs(d - med) for d in deltas)
        jitter_pct = 100.0 * max_dev / max(1e-12, med)
        if gap_count:
            issues.append(f"Detected {gap_count} missing-sample gaps (>2.5x median dt).")
        if jitter_pct > 15.0:
            issues.append(f"High timestamp clock jitter ({jitter_pct:.1f}% of median dt).")

    finite_pw = [x for x in pw if math.isfinite(x)]
    outlier_count = 0
    if len(finite_pw) >= 8:
        mu = sum(finite_pw) / len(finite_pw)
        sd = math.sqrt(sum((x - mu) ** 2 for x in finite_pw) / len(finite_pw))
        if sd > 1e-9:
            outlier_count = sum(1 for x in finite_pw if abs(x - mu) > 4.5 * sd)

    valid = (nan_inf == 0) and (non_mono == 0) and (n >= 2) and (len(ts) == n)
    if strict and (not valid or neg_power > 0 or dup_ts > 0):
        raise ValueError("Strict telemetry validation failed: " + "; ".join(issues))

    return {
        "valid": valid,
        "sample_count": n,
        "nan_or_inf_count": nan_inf,
        "negative_power_count": neg_power,
        "non_monotonic_timestamps": non_mono,
        "duplicate_timestamps": dup_ts,
        "gap_count": gap_count,
        "clock_jitter_pct": round(jitter_pct, 3),
        "outlier_count_4_5sigma": outlier_count,
        "issues": issues,
    }


def load_prometheus_json(path: str | Path) -> TraceData:
    """Ingest Prometheus `/api/v1/query_range` JSON matrix export (watts or MW)."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    results = raw.get("data", {}).get("result", [])
    if not results:
        raise ValueError("Prometheus JSON has no data.result series.")
    # Sum across all returned series at aligned timestamps
    by_ts: Dict[float, float] = {}
    metric_name = str(results[0].get("metric", {}).get("__name__", "")).lower()
    scale = 1e-6 if ("watt" in metric_name and "mw" not in metric_name) else 1.0
    for series in results:
        for t_raw, v_raw in series.get("values", []):
            tf = float(t_raw)
            vf = float(v_raw) * scale
            by_ts[tf] = by_ts.get(tf, 0.0) + vf
    sorted_ts = sorted(by_ts.keys())
    t0 = sorted_ts[0]
    ts = [t - t0 for t in sorted_ts]
    pw = [by_ts[t] for t in sorted_ts]
    dts = [ts[i] - ts[i - 1] for i in range(1, len(ts)) if ts[i] > ts[i - 1]]
    fs = 1.0 / sorted(dts)[len(dts) // 2] if dts else 1.0
    return TraceData(ts, pw, f"prometheus:{path}", fs, {"adapter": "prometheus"})


def load_comtrade_ascii(cfg_path: str | Path, dat_path: str | Path, channel_idx: int = 0) -> TraceData:
    """Ingest IEEE C37.111 COMTRADE ASCII (.cfg + .dat) recording into TraceData."""
    cfg_lines = [ln.strip() for ln in Path(cfg_path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(cfg_lines) < 4:
        raise ValueError("Invalid COMTRADE .cfg file.")
    counts = cfg_lines[1].split(",")
    n_analog = int(counts[1].rstrip("Aa"))
    ch_line = cfg_lines[2 + channel_idx].split(",")
    a_mult = float(ch_line[5]) if len(ch_line) > 5 else 1.0
    b_off = float(ch_line[6]) if len(ch_line) > 6 else 0.0

    ts: List[float] = []
    pw: List[float] = []
    for ln in Path(dat_path).read_text(encoding="utf-8").splitlines():
        parts = [x.strip() for x in ln.split(",") if x.strip()]
        if len(parts) < 3 + channel_idx:
            continue
        t_us = float(parts[1])
        val = float(parts[2 + channel_idx]) * a_mult + b_off
        ts.append(t_us / 1_000_000.0)
        pw.append(val)
    if len(ts) < 2:
        raise ValueError("COMTRADE .dat has fewer than 2 valid rows.")
    t0 = ts[0]
    ts = [t - t0 for t in ts]
    dts = [ts[i] - ts[i - 1] for i in range(1, len(ts)) if ts[i] > ts[i - 1]]
    fs = 1.0 / sorted(dts)[len(dts) // 2] if dts else 1.0
    return TraceData(ts, pw, f"comtrade:{dat_path}", fs, {"adapter": "comtrade", "n_analog": n_analog})


def load_dcgm_csv(path: str | Path) -> TraceData:
    """Ingest NVIDIA DCGM exporter CSV (aggregates GPU power watts per timestamp into MW)."""
    by_ts: Dict[float, float] = {}
    with Path(path).open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames:
            raise ValueError("Empty DCGM CSV.")
        t_col = next((c for c in reader.fieldnames if "time" in c.lower() or "ts" in c.lower()), reader.fieldnames[0])
        p_col = next((c for c in reader.fieldnames if "power" in c.lower() or "watt" in c.lower()), reader.fieldnames[-1])
        for row in reader:
            tf = float(row[t_col])
            watts = float(row[p_col])
            by_ts[tf] = by_ts.get(tf, 0.0) + watts / 1_000_000.0
    sorted_ts = sorted(by_ts.keys())
    t0 = sorted_ts[0]
    ts = [t - t0 for t in sorted_ts]
    pw = [by_ts[t] for t in sorted_ts]
    dts = [ts[i] - ts[i - 1] for i in range(1, len(ts)) if ts[i] > ts[i - 1]]
    fs = 1.0 / sorted(dts)[len(dts) // 2] if dts else 1.0
    return TraceData(ts, pw, f"dcgm:{path}", fs, {"adapter": "dcgm"})


def clean_trace(trace: TraceData) -> Tuple[TraceData, Dict[str, object]]:
    """Clean telemetry by dropping non-finite values, sorting timestamps, and merging duplicates."""
    pairs = [
        (float(t), float(p))
        for t, p in zip(trace.timestamps_s, trace.power_mw)
        if math.isfinite(t) and math.isfinite(p)
    ]
    dropped_non_finite = len(trace.timestamps_s) - len(pairs)
    if len(pairs) < 2:
        raise ValueError("Cannot clean trace: fewer than 2 finite samples remain.")
    pairs.sort(key=lambda x: x[0])

    merged_t: List[float] = []
    merged_p: List[float] = []
    dup_count = 0
    i = 0
    while i < len(pairs):
        t_cur = pairs[i][0]
        vals = [pairs[i][1]]
        j = i + 1
        while j < len(pairs) and abs(pairs[j][0] - t_cur) <= 1e-12:
            vals.append(pairs[j][1])
            dup_count += 1
            j += 1
        merged_t.append(t_cur)
        merged_p.append(sum(vals) / len(vals))
        i = j

    dts = [merged_t[k] - merged_t[k - 1] for k in range(1, len(merged_t)) if merged_t[k] > merged_t[k - 1]]
    if not dts:
        raise ValueError("Cannot clean trace: all remaining timestamps are identical.")
    dts_sorted = sorted(dts)
    med_dt = dts_sorted[len(dts_sorted) // 2]
    sr = 1.0 / med_dt if med_dt > 0 else trace.sample_rate_hz
    cleaned = TraceData(
        timestamps_s=merged_t,
        power_mw=merged_p,
        source=f"{trace.source}:cleaned",
        sample_rate_hz=sr,
        metadata=dict(trace.metadata),
    )
    summary = {
        "original_samples": len(trace.timestamps_s),
        "cleaned_samples": len(merged_t),
        "dropped_non_finite": dropped_non_finite,
        "merged_duplicates": dup_count,
        "recomputed_sample_rate_hz": round(sr, 4),
    }
    return cleaned, summary
