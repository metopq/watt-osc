"""Minimum-steel BESS / supercapacitor sizing from residual power waveform."""

from __future__ import annotations

import math
from typing import Dict

from .models import TraceData


def size_bess(
    trace: TraceData,
    target_ramp_mw_per_s: float = 5.0,
    round_trip_efficiency: float = 0.90,
    usable_soc_window: float = 0.80,
    capex_usd_per_kwh: float = 280.0,
    capex_usd_per_kw: float = 150.0,
) -> Dict[str, object]:
    """Size the minimum energy storage buffer to clamp ramp rate and flatten AC ripple.

    Integrates P_bess(t) = P_grid_target(t) - P_load(t) where P_grid_target(t) is
    rate-limited to ±target_ramp_mw_per_s around a moving average baseline.
    Returns both bare usable energy and nameplated sizing (accounting for
    round-trip efficiency and usable state-of-charge window).
    """
    p = trace.power_mw
    t = trace.timestamps_s
    n = len(p)
    if n < 2:
        raise ValueError("Need at least 2 samples to size BESS.")

    # Simulate an ideal ramp-rate-limited grid envelope
    grid = [p[0]] * n
    for i in range(1, n):
        dt = max(1e-9, t[i] - t[i - 1])
        max_delta = target_ramp_mw_per_s * dt
        delta = p[i] - grid[i - 1]
        if delta > max_delta:
            grid[i] = grid[i - 1] + max_delta
        elif delta < -max_delta:
            grid[i] = grid[i - 1] - max_delta
        else:
            grid[i] = p[i]

    # Residual power handled by BESS (positive = discharge, negative = charge)
    res = [p[i] - grid[i] for i in range(n)]
    peak_discharge_mw = max(0.0, max(res))
    peak_charge_mw = max(0.0, -min(res))
    rated_power_mw = max(peak_discharge_mw, peak_charge_mw)

    # Energy excursion via cumulative trapezoidal integration (MW * s -> MWh)
    soc_mws = 0.0
    soc_min = 0.0
    soc_max = 0.0
    eta_sqrt = math.sqrt(max(0.1, min(1.0, round_trip_efficiency)))
    for i in range(1, n):
        dt = max(0.0, t[i] - t[i - 1])
        avg_p = 0.5 * (res[i] + res[i - 1])
        if avg_p >= 0:
            # Discharging loses sqrt(eta) on the way out
            soc_mws -= (avg_p / eta_sqrt) * dt
        else:
            # Charging stores sqrt(eta)
            soc_mws -= (avg_p * eta_sqrt) * dt
        if soc_mws < soc_min:
            soc_min = soc_mws
        if soc_mws > soc_max:
            soc_max = soc_mws

    usable_mwh = (soc_max - soc_min) / 3600.0
    nameplate_mwh = usable_mwh / max(0.1, min(1.0, usable_soc_window))
    c_rate = rated_power_mw / nameplate_mwh if nameplate_mwh > 1e-6 else 0.0

    # Rough hardware class recommendation from required C-rate
    if c_rate > 10.0:
        recommended_tech = "Rack-level supercapacitors / ultracapacitors (sub-second pulse duty)"
    elif c_rate > 2.0:
        recommended_tech = "High-power LFP / LTO battery or hybrid supercap + BESS"
    else:
        recommended_tech = "Standard utility LFP BESS (energy + ramp buffering)"

    est_capex_usd = (
        nameplate_mwh * 1000.0 * capex_usd_per_kwh + rated_power_mw * 1000.0 * capex_usd_per_kw
    )

    return {
        "target_ramp_mw_per_s": round(target_ramp_mw_per_s, 3),
        "peak_discharge_mw": round(peak_discharge_mw, 4),
        "peak_charge_mw": round(peak_charge_mw, 4),
        "rated_power_mw": round(rated_power_mw, 4),
        "usable_energy_mwh": round(usable_mwh, 6),
        "nameplate_energy_mwh": round(nameplate_mwh, 6),
        "effective_c_rate": round(c_rate, 2),
        "round_trip_efficiency": round_trip_efficiency,
        "usable_soc_window": usable_soc_window,
        "recommended_technology": recommended_tech,
        "indicative_capex_usd": round(est_capex_usd, 0),
    }
