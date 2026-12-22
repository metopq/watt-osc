"""Engine 6 — Physically Consistent Multi-Chemistry & Hybrid BESS Lifecycle Optimization.

Fixes Stage 0 Findings:
  - F-03: Enforces hard per-technology C-rate ceilings (never recommends impossible 4,573C
    ratings) and uses technology-specific $/kW, $/kWh, RTE, cycle life, calendar aging, and
    10-year NPV lifecycle TCO.
  - F-04: Anchors the rate-limited grid envelope at steady-state mean(P) instead of arbitrary
    p[0], eliminating the 3.32x start-sample sizing artifact.
  - Adds Hybrid Supercapacitor + LFP frequency-split sizing and sensitivity analysis.
"""

from __future__ import annotations

import math
from typing import Dict, List

from .models import TraceData


STORAGE_TECHNOLOGIES: Dict[str, Dict[str, float | str]] = {
    "lfp": {
        "label": "Utility LFP Battery (LiFePO4)",
        "max_c_rate": 2.0,
        "rte": 0.88,
        "dod": 0.80,
        "capex_usd_per_kwh": 280.0,
        "capex_usd_per_kw": 150.0,
        "opex_pct_capex_yr": 0.02,
        "cycle_life": 6000.0,
        "calendar_life_yr": 15.0,
        "response_ms": 20.0,
    },
    "lto": {
        "label": "High-Power LTO Battery (Lithium Titanate)",
        "max_c_rate": 6.0,
        "rte": 0.92,
        "dod": 0.85,
        "capex_usd_per_kwh": 650.0,
        "capex_usd_per_kw": 160.0,
        "opex_pct_capex_yr": 0.02,
        "cycle_life": 15000.0,
        "calendar_life_yr": 20.0,
        "response_ms": 10.0,
    },
    "supercapacitor": {
        "label": "Rack / Substation Ultracapacitor Bank",
        "max_c_rate": 120.0,
        "rte": 0.95,
        "dod": 0.75,
        "capex_usd_per_kwh": 8500.0,
        "capex_usd_per_kw": 180.0,
        "opex_pct_capex_yr": 0.015,
        "cycle_life": 500000.0,
        "calendar_life_yr": 15.0,
        "response_ms": 2.0,
    },
    "flywheel": {
        "label": "High-Speed Kinetic Flywheel Array",
        "max_c_rate": 60.0,
        "rte": 0.90,
        "dod": 0.85,
        "capex_usd_per_kwh": 4500.0,
        "capex_usd_per_kw": 250.0,
        "opex_pct_capex_yr": 0.025,
        "cycle_life": 1000000.0,
        "calendar_life_yr": 20.0,
        "response_ms": 5.0,
    },
}


def _rate_limited_residual(
    timestamps_s: List[float], power_mw: List[float], target_ramp_mw_per_s: float
) -> List[float]:
    """Compute P_bess(t) = P_load(t) - P_grid(t) anchored at steady-state mean (Fixes F-04)."""
    n = len(power_mw)
    mean_p = sum(power_mw) / n
    grid = [mean_p] * n
    for i in range(1, n):
        dt = max(1e-9, timestamps_s[i] - timestamps_s[i - 1])
        max_delta = target_ramp_mw_per_s * dt
        delta = power_mw[i] - grid[i - 1]
        if delta > max_delta:
            grid[i] = grid[i - 1] + max_delta
        elif delta < -max_delta:
            grid[i] = grid[i - 1] - max_delta
        else:
            grid[i] = power_mw[i]
    return [power_mw[i] - grid[i] for i in range(n)]


def _evaluate_technology(
    tech_key: str,
    timestamps_s: List[float],
    res_mw: List[float],
    horizon_years: float = 10.0,
    discount_rate: float = 0.08,
    electricity_usd_per_mwh: float = 65.0,
    spec_overrides: Dict[str, float] | None = None,
) -> Dict[str, object]:
    spec = dict(STORAGE_TECHNOLOGIES[tech_key])
    if spec_overrides:
        spec.update(spec_overrides)
    rte = float(spec["rte"])
    dod = float(spec["dod"])
    max_c = float(spec["max_c_rate"])
    eta_sqrt = math.sqrt(rte)

    peak_discharge = max(0.0, max(res_mw))
    peak_charge = max(0.0, -min(res_mw))
    rated_mw = max(peak_discharge, peak_charge)

    soc_mws = 0.0
    soc_min = 0.0
    soc_max = 0.0
    throughput_mws = 0.0
    for i in range(1, len(res_mw)):
        dt = max(0.0, timestamps_s[i] - timestamps_s[i - 1])
        avg_p = 0.5 * (res_mw[i] + res_mw[i - 1])
        throughput_mws += abs(avg_p) * dt
        if avg_p >= 0:
            soc_mws -= (avg_p / eta_sqrt) * dt
        else:
            soc_mws -= (avg_p * eta_sqrt) * dt
        soc_min = min(soc_min, soc_mws)
        soc_max = max(soc_max, soc_mws)

    usable_mwh = (soc_max - soc_min) / 3600.0
    energy_driven_mwh = usable_mwh / dod
    # Enforce hard physical C-rate ceiling (Fixes F-03!)
    power_driven_mwh = rated_mw / max_c if rated_mw > 0 else 0.0
    nameplate_mwh = max(energy_driven_mwh, power_driven_mwh)
    effective_c = rated_mw / nameplate_mwh if nameplate_mwh > 1e-9 else 0.0
    sizing_regime = "power_limited_c_rate_floor" if power_driven_mwh > energy_driven_mwh else "energy_limited"

    capex = (
        nameplate_mwh * 1000.0 * float(spec["capex_usd_per_kwh"])
        + rated_mw * 1000.0 * float(spec["capex_usd_per_kw"])
    )

    # Annualized equivalent full cycles & degradation replacement estimate
    duration_s = max(1e-6, timestamps_s[-1] - timestamps_s[0])
    annual_throughput_mwh = (throughput_mws / 3600.0) * (31_536_000.0 / duration_s)
    annual_efc = (annual_throughput_mwh / (2.0 * max(1e-9, nameplate_mwh))) if nameplate_mwh > 0 else 0.0
    cycle_life_yr = float(spec["cycle_life"]) / max(1e-6, annual_efc) if annual_efc > 0 else float(spec["calendar_life_yr"])
    effective_life_yr = min(float(spec["calendar_life_yr"]), max(1.0, cycle_life_yr))
    replacements = int(math.floor((horizon_years - 1e-6) / effective_life_yr)) if rated_mw > 0 else 0

    # NPV of OpEx + RTE energy loss + mid-life replacements
    if discount_rate < 0.0:
        raise ValueError(f"discount_rate must be >= 0, got {discount_rate}")
    annuity = horizon_years if discount_rate == 0.0 else (1.0 - (1.0 + discount_rate) ** (-horizon_years)) / discount_rate
    annual_opex = capex * float(spec["opex_pct_capex_yr"])
    annual_loss_usd = annual_throughput_mwh * (1.0 - rte) * 0.5 * electricity_usd_per_mwh
    repl_npv = 0.0
    for k in range(1, replacements + 1):
        yr = k * effective_life_yr
        repl_npv += (capex * 0.65) / ((1.0 + discount_rate) ** yr)

    tco_10yr = capex + (annual_opex + annual_loss_usd) * annuity + repl_npv

    return {
        "technology": tech_key,
        "label": str(spec["label"]),
        "rated_power_mw": round(rated_mw, 4),
        "usable_energy_mwh": round(usable_mwh, 6),
        "nameplate_energy_mwh": round(nameplate_mwh, 6),
        "effective_c_rate": round(effective_c, 3),
        "max_allowed_c_rate": max_c,
        "sizing_regime": sizing_regime,
        "estimated_life_years": round(effective_life_yr, 2),
        "replacements_in_10yr": replacements,
        "indicative_capex_usd": round(capex, 0),
        "lifecycle_tco_10yr_usd": round(tco_10yr, 0),
    }


def _moving_average(vals: List[float], win: int) -> List[float]:
    n = len(vals)
    w = max(1, min(win, n))
    half = w // 2
    out = [0.0] * n
    prefix = [0.0] * (n + 1)
    for i, v in enumerate(vals):
        prefix[i + 1] = prefix[i] + v
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out[i] = (prefix[hi] - prefix[lo]) / (hi - lo)
    return out


def size_bess(
    trace: TraceData,
    target_ramp_mw_per_s: float = 5.0,
    round_trip_efficiency: float = 0.90,
    usable_soc_window: float = 0.80,
    capex_usd_per_kwh: float = 280.0,
    capex_usd_per_kw: float = 150.0,
    electricity_usd_per_mwh: float = 65.0,
) -> Dict[str, object]:
    """Size single-chemistry and hybrid (Supercap + LFP) BESS under hard physical C-rate ceilings."""
    if not math.isfinite(target_ramp_mw_per_s) or target_ramp_mw_per_s <= 0.0:
        raise ValueError(f"target_ramp_mw_per_s must be positive, got {target_ramp_mw_per_s}")
    if not (0.0 < round_trip_efficiency <= 1.0):
        raise ValueError(f"round_trip_efficiency must be in (0, 1], got {round_trip_efficiency}")
    if not (0.0 < usable_soc_window <= 1.0):
        raise ValueError(f"usable_soc_window must be in (0, 1], got {usable_soc_window}")
    p = trace.power_mw
    t = trace.timestamps_s
    if not all(math.isfinite(x) for x in p) or not all(math.isfinite(x) for x in t):
        raise ValueError("Non-finite (NaN/Inf) values detected in trace for BESS sizing.")
    if len(p) < 2:
        raise ValueError("Need at least 2 samples to size BESS.")
    for i in range(1, len(t)):
        if t[i] < t[i - 1]:
            raise ValueError(f"Non-monotonic timestamps at index {i}: {t[i]} < {t[i - 1]}")
    if t[-1] <= t[0]:
        raise ValueError(f"Trace duration must be positive (t[-1] > t[0]), got {t[-1] - t[0]}")

    res = _rate_limited_residual(t, p, target_ramp_mw_per_s)

    lfp_overrides: Dict[str, float] = {}
    if abs(round_trip_efficiency - 0.90) > 1e-12:
        lfp_overrides["rte"] = round_trip_efficiency
    if abs(usable_soc_window - 0.80) > 1e-12:
        lfp_overrides["dod"] = usable_soc_window
    if abs(capex_usd_per_kwh - 280.0) > 1e-12:
        lfp_overrides["capex_usd_per_kwh"] = capex_usd_per_kwh
    if abs(capex_usd_per_kw - 150.0) > 1e-12:
        lfp_overrides["capex_usd_per_kw"] = capex_usd_per_kw

    all_tech = {
        k: _evaluate_technology(
            k,
            t,
            res,
            electricity_usd_per_mwh=electricity_usd_per_mwh,
            spec_overrides=(lfp_overrides if k == "lfp" and lfp_overrides else None),
        )
        for k in STORAGE_TECHNOLOGIES
    }

    # Hybrid split: low-frequency (LFP, ~2s moving average) + high-frequency (Supercap)
    win = max(3, int(round(2.0 * trace.sample_rate_hz)))
    low_freq_res = _moving_average(res, win)
    high_freq_res = [r - lf for r, lf in zip(res, low_freq_res)]
    hyb_lfp = _evaluate_technology("lfp", t, low_freq_res, electricity_usd_per_mwh=electricity_usd_per_mwh)
    hyb_sc = _evaluate_technology("supercapacitor", t, high_freq_res, electricity_usd_per_mwh=electricity_usd_per_mwh)
    hybrid_capex = hyb_lfp["indicative_capex_usd"] + hyb_sc["indicative_capex_usd"]
    hybrid_tco = hyb_lfp["lifecycle_tco_10yr_usd"] + hyb_sc["lifecycle_tco_10yr_usd"]

    # Pick lowest 10-year lifecycle TCO option
    best_single_key = min(all_tech, key=lambda k: all_tech[k]["lifecycle_tco_10yr_usd"])
    best_single = all_tech[best_single_key]
    use_hybrid = hybrid_tco < best_single["lifecycle_tco_10yr_usd"] * 0.98

    chosen_label = (
        "Hybrid Ultracapacitor (HF pulse) + LFP Battery (LF energy)"
        if use_hybrid
        else str(best_single["label"])
    )
    chosen_capex = hybrid_capex if use_hybrid else best_single["indicative_capex_usd"]
    chosen_tco = hybrid_tco if use_hybrid else best_single["lifecycle_tco_10yr_usd"]

    # Ramp-rate sensitivity sweep (0.5x, 1.0x, 2.0x target ramp)
    sensitivity = {}
    for mult in (0.5, 1.0, 2.0):
        r_m = _rate_limited_residual(t, p, target_ramp_mw_per_s * mult)
        ev = _evaluate_technology(best_single_key, t, r_m, electricity_usd_per_mwh=electricity_usd_per_mwh)
        sensitivity[f"{round(target_ramp_mw_per_s * mult, 2)}_mw_per_s"] = {
            "rated_power_mw": ev["rated_power_mw"],
            "nameplate_energy_mwh": ev["nameplate_energy_mwh"],
            "lifecycle_tco_10yr_usd": ev["lifecycle_tco_10yr_usd"],
        }

    return {
        "target_ramp_mw_per_s": round(target_ramp_mw_per_s, 3),
        "peak_discharge_mw": round(max(0.0, max(res)), 4),
        "peak_charge_mw": round(max(0.0, -min(res)), 4),
        "rated_power_mw": best_single["rated_power_mw"],
        "usable_energy_mwh": best_single["usable_energy_mwh"],
        "nameplate_energy_mwh": best_single["nameplate_energy_mwh"],
        "effective_c_rate": best_single["effective_c_rate"],
        "max_allowed_c_rate": best_single["max_allowed_c_rate"],
        "sizing_regime": best_single["sizing_regime"],
        "round_trip_efficiency": round_trip_efficiency,
        "usable_soc_window": usable_soc_window,
        "recommended_technology": chosen_label,
        "indicative_capex_usd": round(chosen_capex, 0),
        "lifecycle_tco_10yr_usd": round(chosen_tco, 0),
        "all_technologies": all_tech,
        "hybrid_design": {
            "lfp_tier": hyb_lfp,
            "supercapacitor_tier": hyb_sc,
            "combined_capex_usd": round(hybrid_capex, 0),
            "combined_lifecycle_tco_10yr_usd": round(hybrid_tco, 0),
        },
        "overrides_applied": lfp_overrides,
        "assumptions": {
            "ambient_temp_c": 25.0,
            "thermal_derating_applied": False,
            "discount_rate": 0.08,
            "horizon_years": 10.0,
            "design_status": "indicative_screening_only",
        },
        "sensitivity": sensitivity,
    }
