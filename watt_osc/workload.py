"""Engine 3 — AI Cluster Workload-to-Power Correlation & Synchronization Risk Predictor."""

from __future__ import annotations

import math
from typing import Dict, List, Optional


ACCELERATOR_PROFILES: Dict[str, Dict[str, float]] = {
    "nvidia_h100": {"tdp_w": 700.0, "idle_w": 110.0, "allreduce_drop_pct": 32.0, "checkpoint_drop_pct": 55.0},
    "nvidia_b200": {"tdp_w": 1000.0, "idle_w": 160.0, "allreduce_drop_pct": 36.0, "checkpoint_drop_pct": 58.0},
    "nvidia_gb200_nvl72": {"tdp_w": 120000.0, "idle_w": 22000.0, "allreduce_drop_pct": 34.0, "checkpoint_drop_pct": 60.0},
    "amd_mi300x": {"tdp_w": 750.0, "idle_w": 130.0, "allreduce_drop_pct": 30.0, "checkpoint_drop_pct": 52.0},
    "tpu_v5p": {"tdp_w": 450.0, "idle_w": 85.0, "allreduce_drop_pct": 25.0, "checkpoint_drop_pct": 48.0},
}


def _pearson(x: List[float], y: List[float]) -> float:
    n = min(len(x), len(y))
    if n < 3:
        return 0.0
    mx = sum(x[:n]) / n
    my = sum(y[:n]) / n
    num = sum((x[i] - mx) * (y[i] - my) for i in range(n))
    dx = math.sqrt(sum((x[i] - mx) ** 2 for i in range(n)))
    dy = math.sqrt(sum((y[i] - my) ** 2 for i in range(n)))
    if dx < 1e-12 or dy < 1e-12:
        return 0.0
    return num / (dx * dy)


def correlate_workload_power(
    power_mw: List[float],
    collective_activity: List[float],
    sample_rate_hz: float,
    max_lag_samples: int = 10,
) -> Dict[str, object]:
    """Cross-correlate collective communication intensity (e.g., AllReduce/Checkpoint) with power draw.

    Negative correlation at lag >= 0 indicates collective barriers precede or coincide with
    sharp power troughs, enabling predictive pre-ramp mitigation.
    """
    n = min(len(power_mw), len(collective_activity))
    if n < 6:
        raise ValueError("Need at least 6 aligned samples for workload-power correlation.")

    p = power_mw[:n]
    c = collective_activity[:n]
    best_lag = 0
    best_corr = _pearson(c, p)

    for lag in range(-max_lag_samples, max_lag_samples + 1):
        if abs(lag) >= n - 3:
            continue
        if lag >= 0:
            r = _pearson(c[: n - lag], p[lag:])
        else:
            r = _pearson(c[-lag:], p[: n + lag])
        if abs(r) > abs(best_corr):
            best_corr = r
            best_lag = lag

    dt = 1.0 / sample_rate_hz if sample_rate_hz > 0 else 1.0
    return {
        "zero_lag_pearson_r": round(_pearson(c, p), 4),
        "best_lag_samples": best_lag,
        "best_lag_s": round(best_lag * dt, 4),
        "best_lag_pearson_r": round(best_corr, 4),
        "predictive_lead_available": best_lag > 0 and abs(best_corr) >= 0.45,
        "interpretation": (
            "Collective communication precedes power troughs (predictive lead signal available)."
            if best_lag > 0 and best_corr <= -0.45
            else (
                "Strong contemporaneous workload-power coupling detected."
                if abs(best_corr) >= 0.45
                else "Weak linear coupling between provided collective signal and power."
            )
        ),
    }


def estimate_cluster_synchronization_risk(
    fleet: List[Dict[str, object]],
    synchronized_fraction: float = 0.85,
) -> Dict[str, object]:
    """Estimate worst-case MW swing across heterogeneous GPU/TPU fleets during AllReduce/Checkpoint."""
    total_tdp_mw = 0.0
    total_allreduce_drop_mw = 0.0
    total_checkpoint_drop_mw = 0.0
    breakdown: List[Dict[str, object]] = []

    sync = max(0.0, min(1.0, synchronized_fraction))
    for entry in fleet:
        acc = str(entry.get("accelerator", "nvidia_h100")).lower()
        count = int(entry.get("count", 0))
        spec = ACCELERATOR_PROFILES.get(acc, ACCELERATOR_PROFILES["nvidia_h100"])
        tdp_mw = count * spec["tdp_w"] / 1_000_000.0
        ar_drop = tdp_mw * (spec["allreduce_drop_pct"] / 100.0) * sync
        ck_drop = tdp_mw * (spec["checkpoint_drop_pct"] / 100.0) * sync
        total_tdp_mw += tdp_mw
        total_allreduce_drop_mw += ar_drop
        total_checkpoint_drop_mw += ck_drop
        breakdown.append(
            {
                "accelerator": acc,
                "count": count,
                "rated_it_mw": round(tdp_mw, 3),
                "allreduce_swing_mw": round(ar_drop, 3),
                "checkpoint_swing_mw": round(ck_drop, 3),
            }
        )

    risk_level = (
        "CRITICAL"
        if total_checkpoint_drop_mw >= 50.0
        else ("HIGH" if total_checkpoint_drop_mw >= 20.0 else "MODERATE")
    )
    return {
        "synchronized_fraction": round(sync, 3),
        "total_rated_it_mw": round(total_tdp_mw, 3),
        "worst_case_allreduce_swing_mw": round(total_allreduce_drop_mw, 3),
        "worst_case_checkpoint_swing_mw": round(total_checkpoint_drop_mw, 3),
        "synchronization_risk_level": risk_level,
        "fleet_breakdown": breakdown,
    }


def analyze_jobs_synchronization(jobs: List[object], sample_rate_hz: float) -> Dict[str, object]:
    """Compute pairwise Pearson correlation across multi-job power waveforms to detect synchronization risk."""
    m = len(jobs)
    if m < 2:
        return {
            "job_count": m,
            "sample_rate_hz": round(sample_rate_hz, 4),
            "mean_pairwise_correlation": 0.0,
            "max_pairwise_correlation": 0.0,
            "synchronized_pairs": [],
            "risk_level": "low",
        }
    corrs: List[float] = []
    synced_pairs: List[Dict[str, object]] = []
    for i in range(m):
        for j in range(i + 1, m):
            r = _pearson(jobs[i].power_mw, jobs[j].power_mw)
            corrs.append(r)
            if r >= 0.7:
                synced_pairs.append({
                    "job_a": jobs[i].job_id,
                    "job_b": jobs[j].job_id,
                    "pearson_r": round(r, 4),
                })
    mean_r = sum(corrs) / len(corrs)
    max_r = max(corrs)
    risk = "critical" if mean_r >= 0.85 else ("high" if mean_r >= 0.65 else ("moderate" if mean_r >= 0.35 else "low"))
    return {
        "job_count": m,
        "sample_rate_hz": round(sample_rate_hz, 4),
        "mean_pairwise_correlation": round(mean_r, 4),
        "max_pairwise_correlation": round(max_r, 4),
        "synchronized_pairs": synced_pairs,
        "risk_level": risk,
    }
