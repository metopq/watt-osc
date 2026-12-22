"""Engine 2 (Grid Stability) — SCR, X/R-aware dV/V, 3-phase/reactive analysis, ride-through, mitigation economics."""

from __future__ import annotations

import math
from typing import Dict, List, Optional

from .bess import size_bess
from .models import JobWaveform, TraceData
from .spectral import compute_amplitude_spectrum, compute_welch_psd
from .stagger import optimize_phase_stagger


def analyze_three_phase(
    v_abc_kv: Optional[List[Tuple[float, float, float]]] = None,
    p_mw: Optional[List[float]] = None,
    q_mvar: Optional[List[float]] = None,
    freq_hz: Optional[List[float]] = None,
    nominal_freq_hz: float = 60.0,
) -> Dict[str, object]:
    """Analyze three-phase voltage unbalance, reactive power, power factor, and frequency deviation.

    Never infers unavailable electrical quantities: any omitted channel is reported as unavailable.
    """
    result: Dict[str, object] = {
        "voltage_unbalance_available": False,
        "reactive_power_available": False,
        "frequency_available": False,
    }

    if v_abc_kv:
        unbalances = []
        for va, vb, vc in v_abc_kv:
            v_avg = (va + vb + vc) / 3.0
            if v_avg > 1e-9:
                max_dev = max(abs(va - v_avg), abs(vb - v_avg), abs(vc - v_avg))
                unbalances.append(100.0 * max_dev / v_avg)
        if unbalances:
            result["voltage_unbalance_available"] = True
            result["max_voltage_unbalance_pct"] = round(max(unbalances), 4)
            result["mean_voltage_unbalance_pct"] = round(sum(unbalances) / len(unbalances), 4)
            result["ieee_unbalance_pass_2pct"] = max(unbalances) <= 2.0

    if p_mw and q_mvar and len(p_mw) == len(q_mvar):
        s_vals = [math.hypot(p, q) for p, q in zip(p_mw, q_mvar)]
        pfs = [abs(p) / s if s > 1e-9 else 1.0 for p, s in zip(p_mw, s_vals)]
        result["reactive_power_available"] = True
        result["peak_apparent_mva"] = round(max(s_vals), 4)
        result["reactive_swing_mvar"] = round(max(q_mvar) - min(q_mvar), 4)
        result["min_power_factor"] = round(min(pfs), 4)
        result["mean_power_factor"] = round(sum(pfs) / len(pfs), 4)

    if freq_hz:
        devs = [f - nominal_freq_hz for f in freq_hz]
        max_abs_dev = max(abs(d) for d in devs)
        result["frequency_available"] = True
        result["nominal_freq_hz"] = nominal_freq_hz
        result["max_abs_freq_dev_hz"] = round(max_abs_dev, 4)
        result["min_freq_hz"] = round(min(freq_hz), 4)
        result["max_freq_hz"] = round(max(freq_hz), 4)
        result["within_continuous_band_0_5hz"] = max_abs_dev <= 0.5

    return result


def analyze_grid_impact(
    trace: TraceData,
    short_circuit_mva: float = 1000.0,
    power_factor: float = 0.95,
    x_over_r: float = 10.0,
    electricity_usd_per_mwh: float = 65.0,
) -> Dict[str, object]:
    """Compute weak-grid voltage sensitivity (X/R-aware), SCR, spectral entropy, and THDL.

    First-order voltage drop sensitivity at PCC:
      cos(theta_z) = 1 / sqrt(1 + (X/R)^2), sin(theta_z) = (X/R) / sqrt(1 + (X/R)^2)
      dV/V (%) ~= 100 * (dP * cos(theta_z) + dQ * sin(theta_z)) / S_sc
    where dQ is estimated from constant power factor only when reactive telemetry is absent
    (explicitly tagged as an assumption).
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
    xr = max(0.1, x_over_r)

    scr = sc_mva / max(1e-6, peak_mw)
    # X/R-aware voltage sensitivity
    z_norm = math.sqrt(1.0 + xr * xr)
    r_frac = 1.0 / z_norm
    x_frac = xr / z_norm
    tan_phi = math.sqrt(max(0.0, 1.0 - pf * pf)) / pf
    dq_assumed_mvar = swing_mw * tan_phi
    dv_pct = 100.0 * (swing_mw * r_frac + dq_assumed_mvar * x_frac) / sc_mva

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

    # THDL (%) using Welch PSD band integral (Parseval-consistent!)
    band_var = 0.0
    for i in range(1, len(psd_f)):
        if 0.1 <= psd_f[i] <= min(20.0, nyquist):
            band_var += 0.5 * (psd_v[i - 1] + psd_v[i]) * (psd_f[i] - psd_f[i - 1])
    thdl_pct = 100.0 * math.sqrt(max(0.0, band_var)) / max(1e-6, mean_mw)

    flicker_proxy = round(dv_pct / 1.5, 3)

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

    padding_avg_mw = max(0.0, peak_mw - mean_mw)
    annual_waste_mwh = padding_avg_mw * 8760.0
    annual_waste_usd = annual_waste_mwh * electricity_usd_per_mwh

    return {
        "grid_strength": {
            "short_circuit_mva": round(sc_mva, 2),
            "x_over_r_ratio": round(xr, 2),
            "assumed_power_factor": round(pf, 3),
            "peak_load_mw": round(peak_mw, 4),
            "scr": round(scr, 3),
            "grid_class": grid_class,
            "estimated_dv_pct": round(dv_pct, 3),
            "flicker_severity_proxy": flicker_proxy,
            "assumption_note": "dQ estimated from constant power_factor; supply measured Q_mvar via analyze_three_phase for exact reactive impact.",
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
    """Compare 4 mitigation strategies on the same multi-job cluster with physically consistent BESS."""
    stagger = optimize_phase_stagger(jobs, sample_rate_hz, search_steps=search_steps, method="auto")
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
    tco_saved_usd = bess_base["lifecycle_tco_10yr_usd"] - bess_opt["lifecycle_tco_10yr_usd"]
    power_saved_mw = bess_base["rated_power_mw"] - bess_opt["rated_power_mw"]

    return {
        "job_count": len(jobs),
        "target_ramp_mw_per_s": target_ramp_mw_per_s,
        "optimizer_method": stagger["method"],
        "strategies": {
            "1_no_mitigation": {
                "energy_overhead_pct": 0.0,
                "dynamic_range_mw": stagger["baseline"]["dynamic_range_mw"],
                "max_ramp_mw_per_s": stagger["baseline"]["max_ramp_mw_per_s"],
                "ac_rms_mw": stagger["baseline"]["ac_rms_mw"],
                "bess_capex_usd": 0.0,
                "lifecycle_tco_10yr_usd": 0.0,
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
                "effective_c_rate": bess_base["effective_c_rate"],
                "bess_capex_usd": bess_base["indicative_capex_usd"],
                "lifecycle_tco_10yr_usd": bess_base["lifecycle_tco_10yr_usd"],
                "recommended_tech": bess_base["recommended_technology"],
            },
            "4_watt_osc_stagger_plus_bess": {
                "energy_overhead_pct": stagger["energy_overhead_pct"],
                "dynamic_range_mw": stagger["optimized"]["dynamic_range_mw"],
                "max_ramp_mw_per_s": stagger["optimized"]["max_ramp_mw_per_s"],
                "ac_rms_mw": stagger["optimized"]["ac_rms_mw"],
                "rated_power_mw": bess_opt["rated_power_mw"],
                "nameplate_energy_mwh": bess_opt["nameplate_energy_mwh"],
                "effective_c_rate": bess_opt["effective_c_rate"],
                "bess_capex_usd": bess_opt["indicative_capex_usd"],
                "lifecycle_tco_10yr_usd": bess_opt["lifecycle_tco_10yr_usd"],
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
            "lifecycle_tco_10yr_saved_usd": round(tco_saved_usd, 0),
            "annual_padding_waste_avoided_usd": round(pad_usd_yr, 0),
        },
    }
