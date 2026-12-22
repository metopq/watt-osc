"""Upgrade 3 — Competitor Methodology Emulation & Quantitative Benchmark Harness.

IMPORTANT DISCLOSURE:
This module emulates *publicly documented* algorithmic methodologies (e.g., 1 Hz IT
telemetry scraping, dummy-kernel floor clamping, hardware-only BESS ramp limiting)
on identical traces for controlled engineering comparison. It does NOT reverse-engineer
or access proprietary closed-source competitor binaries or trade secrets.
"""

from __future__ import annotations

from typing import Dict, List

from .bess import size_bess
from .models import PROFILES, JobWaveform, TraceData
from .simulator import simulate_multi_job_cluster, simulate_trace
from .spectral import analyze_spectral
from .stagger import optimize_phase_stagger


def emulate_competitor_approaches(
    target_ramp_mw_per_s: float = 5.0,
    electricity_usd_per_mwh: float = 65.0,
) -> Dict[str, object]:
    """Run controlled side-by-side comparison of publicly documented industry paradigms."""
    # 1. Telemetry Observability Emulation: 50 Hz DFR (watt-osc) vs 1 Hz IT Scraper (Prometheus/DCGM/Kepler default)
    dom_50hz = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
    # Downsample to 1 Hz (every 50th sample) as a 1s Prometheus/DCGM scrape
    ts_1hz = dom_50hz.timestamps_s[::50]
    pw_1hz = dom_50hz.power_mw[::50]
    dom_1hz = TraceData(timestamps_s=ts_1hz, power_mw=pw_1hz, sample_rate_hz=1.0, source="1hz_scraper_emulation")

    s50, f50 = analyze_spectral(dom_50hz, PROFILES["balanced"])
    s1, f1 = analyze_spectral(dom_1hz, PROFILES["balanced"])

    detected_14_7hz_50 = any(14.0 <= float(p["frequency_hz"]) <= 15.5 for p in s50["dominant_peaks"])
    detected_14_7hz_1 = any(14.0 <= float(p["frequency_hz"]) <= 15.5 for p in s1["dominant_peaks"])

    # 2. Mitigation Economics Emulation on 4-job synchronized cluster
    cl = simulate_multi_job_cluster(job_count=4, duration_s=10.0, sample_rate_hz=25.0)
    jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
    fs = cl["sample_rate_hz"]
    n = len(jobs[0].power_mw)
    ts = [i / fs for i in range(n)]

    base_wave = [sum(j.power_mw[i] for j in jobs) for i in range(n)]
    base_trace = TraceData(timestamps_s=ts, power_mw=base_wave, sample_rate_hz=fs, source="synced_baseline")

    # Paradigm A: Hardware-Only BESS (no workload scheduling)
    bess_only = size_bess(base_trace, target_ramp_mw_per_s=target_ramp_mw_per_s, electricity_usd_per_mwh=electricity_usd_per_mwh)

    # Paradigm B: Dummy-Kernel / Power-Floor Clamping (pads troughs up to peak MW)
    peak_mw = max(base_wave)
    mean_mw = sum(base_wave) / n
    wasted_mw = peak_mw - mean_mw
    annual_waste_mwh = wasted_mw * 8760.0
    annual_waste_usd = annual_waste_mwh * electricity_usd_per_mwh

    # Paradigm C: watt-osc Zero-Waste Phase Stagger + Residual BESS
    stag = optimize_phase_stagger(jobs, fs, search_steps=24, method="simulated_annealing")
    opt_wave = stag["optimized_waveform_mw"]
    opt_trace = TraceData(timestamps_s=ts, power_mw=opt_wave, sample_rate_hz=fs, source="watt_osc_staggered")
    bess_after = size_bess(opt_trace, target_ramp_mw_per_s=target_ramp_mw_per_s, electricity_usd_per_mwh=electricity_usd_per_mwh)

    return {
        "disclosure": (
            "Emulates publicly documented methodologies (1 Hz IT scraping, dummy-kernel floor clamping, "
            "hardware-only ramp BESS) on synthetic benchmarks. Does not access proprietary competitor code."
        ),
        "telemetry_observability": {
            "watt_osc_50hz_dfr": {
                "nyquist_hz": s50["nyquist_hz"],
                "detected_14_7hz_mode": detected_14_7hz_50,
                "finding_count": len(f50),
            },
            "it_scraper_1hz_emulation": {
                "nyquist_hz": s1["nyquist_hz"],
                "detected_14_7hz_mode": detected_14_7hz_1,
                "finding_count": len(f1),
                "aliasing_blind_spot": not detected_14_7hz_1,
            },
        },
        "mitigation_paradigms": {
            "hardware_only_bess": {
                "energy_overhead_pct": 0.0,
                "required_bess_mw": bess_only["rated_power_mw"],
                "indicative_capex_usd": bess_only["indicative_capex_usd"],
                "lifecycle_tco_10yr_usd": bess_only["lifecycle_tco_10yr_usd"],
            },
            "dummy_kernel_floor_clamping": {
                "energy_overhead_pct": round(wasted_mw / max(mean_mw, 1e-9) * 100.0, 2),
                "wasted_power_mw": round(wasted_mw, 4),
                "annual_wasted_electricity_usd": round(annual_waste_usd, 2),
                "required_bess_mw": 0.0,
            },
            "watt_osc_stagger_plus_residual_bess": {
                "energy_overhead_pct": stag["energy_overhead_pct"],
                "ac_rms_reduction_pct": stag["reduction_pct"]["ac_rms_mw"],
                "required_bess_mw": bess_after["rated_power_mw"],
                "indicative_capex_usd": bess_after["indicative_capex_usd"],
                "lifecycle_tco_10yr_usd": bess_after["lifecycle_tco_10yr_usd"],
                "capex_saved_vs_hw_only_usd": round(bess_only["indicative_capex_usd"] - bess_after["indicative_capex_usd"], 2),
                "tco_10yr_saved_vs_hw_only_usd": round(bess_only["lifecycle_tco_10yr_usd"] - bess_after["lifecycle_tco_10yr_usd"], 2),
            },
        },
    }
