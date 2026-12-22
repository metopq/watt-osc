"""Advanced grid-stiffness, resonance entropy, and mitigation-economics engine."""

from __future__ import annotations

import math
from typing import Dict, List

from .bess import size_bess
from .models import JobWaveform, TraceData
from .spectral import compute_amplitude_spectrum, compute_welch_psd
from .stagger import optimize_phase_stagger


def analyze_grid_impact(
    trace: TraceData,
    short_circuit_mva: float = 1000.0,
    power_factor: float = 0.95,
    electricity_usd_per_mwh: float = 65.0,
) -> Dict[str, object]:
    """Compute weak-grid voltage swing, SCR, spectral entropy, THDL, and resonance risk.

    Uses standard bulk-power sensitivity approximation:
      SCR = S_sc / P_peak
      dV/V (%) ~= 100 * (dP_range / S_sc)
    Spectral entropy (0..1) distinguishes coherent single-frequency resonance
    (dangerous Dominion-class modes, H_s < 0.40) from benign broadband jitter.
    """
    p = trace.power_mw
    n = len(p)
    if n < 8:
        raise ValueError("Need at least 8 samples for grid-impact analysis.")

    peak_mw = trace.peak_mw
    mean_mw = trace.mean_mw
    swing_mw = peak_mw - trace.min_mw
    sc_mva = max(1.0, short_circuit_mva)
    pf = max(0.5, min(1.0, power_factor))

    # Short-Circuit Ratio (SCR < 3.0 = weak grid, < 2.0 = very weak)
    scr = sc_mva / max(1e-6, peak_mw)
    apparent_swing_mva = swing_mw / pf
    dv_pct = 100.0 * apparent_swing_mva / sc_mva

    # Spectral entropy from Welch PSD across 0.01 - min(20, Nyquist) Hz
    psd_f, psd_v = compute_welch_psd(p, trace.sample_rate_hz)
    nyquist = trace.sample_rate_hz / 2.0
    band_vals = [v for f, v in zip(psd_f, psd_v) if 0.01 <= f <= min(20.0, nyquist) and v > 0]
    if len(band_vals) >= 2:
        total = sum(band_vals)
        probs = [v / total for v in band_vals]
        raw_h = -sum(pr * math.log(pr) for pr in probs if pr > 0)
        spectral_entropy = raw_h / math.log(len(band_vals))
    else:
        spectral_entropy = 1.0

    # Total Harmonic Distortion of Load (THDL %) vs mean MW over 0.1 - 20 Hz
    freqs, amps = compute_amplitude_spectrum(p, trace.sample_rate_hz)
    harm_sq = sum(a * a for f, a in zip(freqs, amps) if 0.1 <= f <= min(20.0, nyquist))
    thdl_pct = 100.0 * math.sqrt(harm_sq / 2.0) / max(1e-6, mean_mw)

    # Flicker severity proxy (normalized to typical 1.5% step perceptibility threshold)
    flicker_proxy = round(dv_pct / 1.5, 3)

    # Classification
    if scr < 2.0:
        grid_class = "VERY_WEAK_GRID"
    elif scr < 3.0:
        grid_class = "WEAK_GRID"
    elif scr < 5.0:
        grid_class = "MODERATE_GRID"
    else:
        grid_class = "STRONG_GRID"

    if spectral_entropy < 0.35 and thdl_pct >= 2.0:
        resonance_class = "COHERENT_RESONANCE"
    elif spectral_entropy < 0.60 and thdl_pct >= 1.5:
        resonance_class = "SEMI_COHERENT_CYCLING"
    else:
        resonance_class = "BROADBAND_JITTER"

    # Estimate annual energy waste of naive "floor/ceiling padding" (filling valleys to peak)
    padding_avg_mw = max(0.0, peak_mw - mean_mw)
    annual_waste_mwh = padding_avg_mw * 8760.0
    annual_waste_usd = annual_waste_mwh * electricity_usd_per_mwh

    return {
        "grid_strength": {
            "short_circuit_mva": round(sc_mva, 2),
            "peak_load_mw": round(peak_mw, 4),
            "scr": round(scr, 3),
            "grid_class": grid_class,
            "estimated_dv_pct": round(dv_pct, 3),
            "flicker_severity_proxy": flicker_proxy,
        },
        "spectral_coherence": {
            "thdl_pct_0_1_to_20hz": round(thdl_pct, 3),
            "spectral_entropy": round(spectral_entropy, 4),
            "resonance_class": resonance_class,
        },
        "naive_padding_penalty": {
            "extra_avg_mw_to_flatten": round(padding_avg_mw, 4),
            "annual_wasted_mwh": round(annual_waste_mwh, 1),
            "annual_wasted_usd": round(annual_waste_usd, 0),
            "assumption_usd_per_mwh": electricity_usd_per_mwh,
        },
    }


def compare_mitigations(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    target_ramp_mw_per_s: float = 5.0,
    electricity_usd_per_mwh: float = 65.0,
    search_steps: int = 32,
) -> Dict[str, object]:
    """Quantitatively compare 4 mitigation strategies on the same multi-job cluster:

      1. No Mitigation (synchronized baseline)
      2. Dummy-Kernel Valley Filling / Floor Clamping (Oracle AET / GB200 style)
      3. Brute-Force BESS Only (without software phase staggering)
      4. watt-osc Zero-Waste Phase Stagger + Residual Minimum-Steel BESS
    """
    stagger = optimize_phase_stagger(jobs, sample_rate_hz, search_steps=search_steps)
    base_wave = stagger["baseline_waveform_mw"]
    opt_wave = stagger["optimized_waveform_mw"]
    dt = 1.0 / sample_rate_hz if sample_rate_hz > 0 else 1.0
    ts = [i * dt for i in range(len(base_wave))]

    base_trace = TraceData(ts, base_wave, "baseline_synced", sample_rate_hz)
    opt_trace = TraceData(ts, opt_wave, "watt_osc_staggered", sample_rate_hz)

    bess_base = size_bess(base_trace, target_ramp_mw_per_s=target_ramp_mw_per_s)
    bess_opt = size_bess(opt_trace, target_ramp_mw_per_s=target_ramp_mw_per_s)

    base_mean = stagger["baseline"]["mean_mw"]
    base_peak = stagger["baseline"]["peak_mw"]
    pad_mw = max(0.0, base_peak - base_mean)
    pad_mwh_yr = pad_mw * 8760.0
    pad_usd_yr = pad_mwh_yr * electricity_usd_per_mwh

    capex_saved_usd = bess_base["indicative_capex_usd"] - bess_opt["indicative_capex_usd"]
    power_saved_mw = bess_base["rated_power_mw"] - bess_opt["rated_power_mw"]

    return {
        "job_count": len(jobs),
        "target_ramp_mw_per_s": target_ramp_mw_per_s,
        "strategies": {
            "1_no_mitigation": {
                "energy_overhead_pct": 0.0,
                "dynamic_range_mw": stagger["baseline"]["dynamic_range_mw"],
                "max_ramp_mw_per_s": stagger["baseline"]["max_ramp_mw_per_s"],
                "ac_rms_mw": stagger["baseline"]["ac_rms_mw"],
                "bess_capex_usd": 0.0,
                "annual_energy_waste_usd": 0.0,
            },
            "2_dummy_kernel_padding": {
                "energy_overhead_pct": round(100.0 * pad_mw / max(1e-6, base_mean), 2),
                "dynamic_range_mw": 0.0,
                "max_ramp_mw_per_s": 0.0,
                "extra_avg_mw": round(pad_mw, 4),
                "annual_wasted_mwh": round(pad_mwh_yr, 1),
                "annual_energy_waste_usd": round(pad_usd_yr, 0),
                "note": "Flattens load by burning electricity to fill idle valleys up to peak.",
            },
            "3_brute_force_bess_only": {
                "energy_overhead_pct": 0.0,
                "rated_power_mw": bess_base["rated_power_mw"],
                "nameplate_energy_mwh": bess_base["nameplate_energy_mwh"],
                "bess_capex_usd": bess_base["indicative_capex_usd"],
                "recommended_tech": bess_base["recommended_technology"],
            },
            "4_watt_osc_stagger_plus_bess": {
                "energy_overhead_pct": 0.0,
                "dynamic_range_mw": stagger["optimized"]["dynamic_range_mw"],
                "max_ramp_mw_per_s": stagger["optimized"]["max_ramp_mw_per_s"],
                "ac_rms_mw": stagger["optimized"]["ac_rms_mw"],
                "rated_power_mw": bess_opt["rated_power_mw"],
                "nameplate_energy_mwh": bess_opt["nameplate_energy_mwh"],
                "bess_capex_usd": bess_opt["indicative_capex_usd"],
                "annual_energy_waste_usd": 0.0,
                "recommended_tech": bess_opt["recommended_technology"],
            },
        },
        "watt_osc_advantage": {
            "dynamic_range_reduction_pct": stagger["reduction_pct"]["dynamic_range_mw"],
            "ac_rms_reduction_pct": stagger["reduction_pct"]["ac_rms_mw"],
            "ramp_reduction_pct": stagger["reduction_pct"]["max_ramp_mw_per_s"],
            "bess_power_saved_mw": round(power_saved_mw, 4),
            "bess_capex_saved_usd": round(capex_saved_usd, 0),
            "annual_padding_waste_avoided_usd": round(pad_usd_yr, 0),
        },
    }
