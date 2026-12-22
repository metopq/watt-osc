"""Upgrade 1 — Autonomous Research Engine (Hypothesis Testing & Ablation Harness)."""

from __future__ import annotations

import math
import statistics
import time
from typing import Callable, Dict, List, Sequence

from .discovery import compute_harmonic_cancellation_bound, optimize_robust_minimax, optimize_spectral_phasor
from .models import JobWaveform
from .simulator import simulate_multi_job_cluster
from .stagger import optimize_phase_stagger


def _cohens_d(a: List[float], b: List[float]) -> float:
    if len(a) < 2 or len(b) < 2:
        return 0.0
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    pooled = math.sqrt((va + vb) / 2.0)
    return (ma - mb) / pooled if pooled > 1e-12 else 0.0


def run_hypothesis_experiment(
    hypothesis_id: str,
    description: str,
    baseline_fn: Callable[[List[JobWaveform], float, int], Dict[str, object]],
    candidate_fn: Callable[[List[JobWaveform], float, int], Dict[str, object]],
    job_counts: Sequence[int] = (4, 8),
    seeds: Sequence[int] = (0, 1, 2),
    duration_s: float = 8.0,
    sample_rate_hz: float = 20.0,
) -> Dict[str, object]:
    """Execute controlled multi-regime, multi-seed paired trials comparing baseline vs candidate."""
    regime_results: List[Dict[str, object]] = []
    all_base_times: List[float] = []
    all_cand_times: List[float] = []
    all_base_ac: List[float] = []
    all_cand_ac: List[float] = []
    speed_wins = 0
    quality_wins = 0
    total_trials = 0

    for m in job_counts:
        cl = simulate_multi_job_cluster(job_count=m, duration_s=duration_s, sample_rate_hz=sample_rate_hz)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
        bound = compute_harmonic_cancellation_bound(jobs, sample_rate_hz)

        b_times, c_times, b_acs, c_acs = [], [], [], []
        for s in seeds:
            t0 = time.perf_counter()
            rb = baseline_fn(jobs, sample_rate_hz, s)
            bt = (time.perf_counter() - t0) * 1000.0

            t1 = time.perf_counter()
            rc = candidate_fn(jobs, sample_rate_hz, s)
            ct = (time.perf_counter() - t1) * 1000.0

            b_ac = float(rb["optimized"]["ac_rms_mw"])
            c_ac = float(rc["optimized"]["ac_rms_mw"])
            b_times.append(bt)
            c_times.append(ct)
            b_acs.append(b_ac)
            c_acs.append(c_ac)
            all_base_times.append(bt)
            all_cand_times.append(ct)
            all_base_ac.append(b_ac)
            all_cand_ac.append(c_ac)
            total_trials += 1
            if ct < bt:
                speed_wins += 1
            if c_ac <= b_ac * 1.02:
                quality_wins += 1

        regime_results.append(
            {
                "job_count": m,
                "analytical_ac_rms_lower_bound_mw": bound["irreducible_ac_rms_lower_bound_mw"],
                "baseline_mean_ms": round(statistics.mean(b_times), 2),
                "candidate_mean_ms": round(statistics.mean(c_times), 2),
                "speedup_x": round(statistics.mean(b_times) / max(statistics.mean(c_times), 1e-6), 2),
                "baseline_mean_ac_rms_mw": round(statistics.mean(b_acs), 4),
                "candidate_mean_ac_rms_mw": round(statistics.mean(c_acs), 4),
            }
        )

    mean_speedup = statistics.mean(all_base_times) / max(statistics.mean(all_cand_times), 1e-6)
    d_speed = _cohens_d(all_base_times, all_cand_times)
    d_quality = _cohens_d(all_base_ac, all_cand_ac)

    if speed_wins == total_trials and mean_speedup >= 1.5 and quality_wins >= total_trials * 0.7:
        verdict = "SUPPORTED"
    elif speed_wins >= total_trials * 0.5:
        verdict = "INCONCLUSIVE"
    else:
        verdict = "REFUTED"

    return {
        "hypothesis_id": hypothesis_id,
        "description": description,
        "total_trials": total_trials,
        "speed_win_rate": round(speed_wins / max(total_trials, 1), 3),
        "quality_parity_or_better_rate": round(quality_wins / max(total_trials, 1), 3),
        "overall_speedup_x": round(mean_speedup, 2),
        "cohens_d_runtime": round(d_speed, 3),
        "cohens_d_ac_rms": round(d_quality, 3),
        "verdict": verdict,
        "regimes": regime_results,
    }


def run_ablation_harmonic_bins(
    job_count: int = 8,
    bin_counts: Sequence[int] = (2, 4, 8, 16),
    duration_s: float = 8.0,
    sample_rate_hz: float = 20.0,
) -> List[Dict[str, object]]:
    """Ablate retained harmonic bin count K in spectral_phasor to quantify accuracy vs speed."""
    cl = simulate_multi_job_cluster(job_count=job_count, duration_s=duration_s, sample_rate_hz=sample_rate_hz)
    jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
    rows: List[Dict[str, object]] = []
    for k in bin_counts:
        t0 = time.perf_counter()
        res = optimize_spectral_phasor(jobs, sample_rate_hz, max_bins=k, energy_capture=1.0, search_steps=20, seed=42)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        rows.append(
            {
                "max_bins_k": k,
                "retained_bins": res["retained_harmonic_bins"],
                "time_ms": round(dt_ms, 2),
                "ac_rms_mw": res["optimized"]["ac_rms_mw"],
                "ac_rms_reduction_pct": res["reduction_pct"]["ac_rms"],
                "peak_harmonic_mw": res["optimized"]["peak_harmonic_mw"],
            }
        )
    return rows
