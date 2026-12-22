"""Reproducible experimental benchmark suite for watt-osc v2.0.0."""

from __future__ import annotations

import json
import math
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from watt_osc.bess import size_bess
from watt_osc.forecasting import forecast_power
from watt_osc.grid_physics import analyze_grid_impact, compare_mitigations
from watt_osc.models import JobWaveform, PROFILES
from watt_osc.simulator import simulate_multi_job_cluster, simulate_trace
from watt_osc.spectral import analyze_spectral, compute_welch_psd
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.time_domain import analyze_time_domain


def _time_fn(fn, reps: int = 5):
    times_ms = []
    tracemalloc.start()
    out = None
    for _ in range(reps):
        t0 = time.perf_counter()
        out = fn()
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "mean_ms": round(statistics.mean(times_ms), 3),
        "median_ms": round(statistics.median(times_ms), 3),
        "min_ms": round(min(times_ms), 3),
        "max_ms": round(max(times_ms), 3),
        "peak_mem_kb": round(peak_bytes / 1024.0, 2),
        "reps": reps,
    }, out


def run_all() -> dict:
    meta = {
        "python": platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.machine(),
        "cpu_count": __import__("os").cpu_count(),
    }

    # 1. Trace scalability (1k, 4k, 16k samples)
    scalability = {}
    for n_samples in (1000, 4000, 16000):
        dur = n_samples / 50.0
        tr = simulate_trace("dominion", duration_s=dur, sample_rate_hz=50.0, base_mw=100.0)
        stats, _ = _time_fn(
            lambda t=tr: (analyze_time_domain(t, PROFILES["balanced"]), analyze_spectral(t, PROFILES["balanced"])),
            reps=3,
        )
        scalability[f"trace_{n_samples}_samples"] = stats

    # 2. Phase optimizer comparison (Coordinate Descent vs Simulated Annealing vs Differential Evolution vs Auto)
    cluster = simulate_multi_job_cluster(job_count=8, duration_s=10.0, sample_rate_hz=25.0, mw_per_job=15.0)
    jobs = [
        JobWaveform(j["job_id"], j["power_mw"], j["priority"], j["max_shift_s"], j["rack_group"])
        for j in cluster["jobs"]
    ]
    opt_cmp = {}
    for method in ("coordinate_descent", "simulated_annealing", "differential_evolution", "auto"):
        stats, res = _time_fn(
            lambda m=method: optimize_phase_stagger(jobs, cluster["sample_rate_hz"], method=m),
            reps=3,
        )
        opt_cmp[method] = {
            "timing": stats,
            "energy_overhead_pct": res["energy_overhead_pct"],
            "dynamic_range_reduction_pct": res["reduction_pct"]["dynamic_range_mw"],
            "ac_rms_reduction_pct": res["reduction_pct"]["ac_rms_mw"],
            "ramp_reduction_pct": res["reduction_pct"]["max_ramp_mw_per_s"],
            "peak_harmonic_reduction_pct": res["reduction_pct"]["peak_harmonic_mw"],
        }

    # 3. Physics verification (Parseval AC RMS + BESS C-rate & start-sample invariance)
    dom = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
    mean_p = sum(dom.power_mw) / len(dom.power_mw)
    true_std = math.sqrt(sum((x - mean_p) ** 2 for x in dom.power_mw) / len(dom.power_mw))
    s_sum, _ = analyze_spectral(dom, PROFILES["balanced"])
    bess_norm = size_bess(dom, target_ramp_mw_per_s=5.0)
    pk_i = max(range(len(dom.power_mw)), key=lambda i: dom.power_mw[i])
    dom_shift = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
    dom_shift.power_mw = dom_shift.power_mw[pk_i:] + dom_shift.power_mw[:pk_i]
    bess_shift = size_bess(dom_shift, target_ramp_mw_per_s=5.0)

    # Optional SciPy differential check
    scipy_diff = None
    try:
        import numpy as np
        from scipy import signal as sp_sig
        f_our, psd_our = compute_welch_psd(dom.power_mw, dom.sample_rate_hz, segment_len=256)
        _, psd_sp = sp_sig.welch(
            np.array(dom.power_mw), fs=dom.sample_rate_hz, window="hann",
            nperseg=256, noverlap=128, detrend="constant", scaling="density",
        )
        max_abs = float(np.max(np.abs(np.array(psd_our) - psd_sp)))
        rel = max_abs / float(np.max(psd_sp))
        scipy_diff = {"max_abs_diff": max_abs, "rel_diff": rel}
    except ImportError:
        pass

    # 4. Forecasting held-out accuracy
    fc = forecast_power(dom, horizon_steps=10)

    # 5. Mitigation economics (4-job synced cluster)
    c4 = simulate_multi_job_cluster(job_count=4, duration_s=10.0, sample_rate_hz=25.0, mw_per_job=25.0)
    j4 = [JobWaveform(j["job_id"], j["power_mw"], j["priority"], j["max_shift_s"], j["rack_group"]) for j in c4["jobs"]]
    mit = compare_mitigations(j4, c4["sample_rate_hz"], target_ramp_mw_per_s=5.0)

    return {
        "environment": meta,
        "scalability": scalability,
        "optimizer_comparison_8_jobs": opt_cmp,
        "physics_verification": {
            "true_ac_rms_mw": round(true_std, 6),
            "reported_ac_rms_mw": s_sum["ac_rms_mw"],
            "welch_parseval_rms_mw": s_sum["welch_parseval_rms_mw"],
            "scipy_welch_differential": scipy_diff,
            "bess_c_rate_normal": bess_norm["effective_c_rate"],
            "bess_c_rate_ceiling": bess_norm["max_allowed_c_rate"],
            "bess_nameplate_mwh_normal": bess_norm["nameplate_energy_mwh"],
            "bess_nameplate_mwh_peak_start": bess_shift["nameplate_energy_mwh"],
            "bess_start_bias_ratio": round(
                bess_shift["nameplate_energy_mwh"] / max(1e-9, bess_norm["nameplate_energy_mwh"]), 4
            ),
            "bess_recommended_tech": bess_norm["recommended_technology"],
            "bess_tco_10yr_usd": bess_norm["lifecycle_tco_10yr_usd"],
        },
        "forecasting_held_out": {
            "best_model": fc["best_held_out_model"],
            "metrics": fc["held_out_metrics"],
        },
        "mitigation_economics_4_jobs": mit["watt_osc_advantage"],
    }


if __name__ == "__main__":
    results = run_all()
    print(json.dumps(results, indent=2))
