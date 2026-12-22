"""Time-domain stability metrics: dP/dt ramp rate, dynamic swing, crest factor, step spikes."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .models import Finding, LimitProfile, TraceData


def analyze_time_domain(
    trace: TraceData, profile: LimitProfile
) -> Tuple[Dict[str, object], List[Finding]]:
    """Audit facility power waveform against time-domain utility interconnection specs."""
    p = trace.power_mw
    t = trace.timestamps_s
    n = len(p)
    findings: List[Finding] = []

    if n < 2:
        return {"sample_count": n}, findings

    mean_mw = trace.mean_mw
    peak_mw = trace.peak_mw
    min_mw = trace.min_mw
    safe_mean = mean_mw if mean_mw > 0 else 1.0
    dynamic_range_mw = peak_mw - min_mw
    dynamic_swing_pct = 100.0 * dynamic_range_mw / safe_mean

    rms_mw = math.sqrt(sum(x * x for x in p) / n)
    crest_factor = peak_mw / rms_mw if rms_mw > 0 else 1.0

    # Ramp rates (dP/dt in MW/s) and step jumps (% of mean MW)
    max_ramp_up = 0.0
    max_ramp_down = 0.0
    max_ramp_ts = t[0]
    max_step_pct = 0.0
    max_step_ts = t[0]
    ramp_exceedances = 0

    for i in range(1, n):
        dt = t[i] - t[i - 1]
        if dt <= 0:
            continue
        dp = p[i] - p[i - 1]
        ramp = dp / dt
        if ramp > max_ramp_up:
            max_ramp_up = ramp
            max_ramp_ts = t[i]
        if ramp < max_ramp_down:
            max_ramp_down = ramp
            if abs(ramp) >= max_ramp_up:
                max_ramp_ts = t[i]
        if abs(ramp) > profile.max_ramp_mw_per_s:
            ramp_exceedances += 1

        step_pct = 100.0 * abs(dp) / safe_mean
        if step_pct > max_step_pct:
            max_step_pct = step_pct
            max_step_ts = t[i]

    max_abs_ramp = max(abs(max_ramp_up), abs(max_ramp_down))

    if max_abs_ramp > profile.max_ramp_mw_per_s:
        findings.append(
            Finding(
                rule_id="WOSC-T01",
                title="Excessive power ramp rate (dP/dt)",
                severity="error",
                domain="time",
                measured_value=max_abs_ramp,
                threshold_value=profile.max_ramp_mw_per_s,
                unit="MW/s",
                message=(
                    f"Maximum ramp rate reaches {max_abs_ramp:.2f} MW/s "
                    f"(+{max_ramp_up:.2f} / {max_ramp_down:.2f} MW/s) across "
                    f"{ramp_exceedances} intervals, exceeding {profile.max_ramp_mw_per_s:.2f} MW/s."
                ),
                remediation=(
                    "Enable staggered job phase starts, gradient-accumulation smoothing, or "
                    "short-duration rack supercapacitor buffering (`watt-osc bess-size`)."
                ),
                timestamp_s=max_ramp_ts,
            )
        )

    if dynamic_swing_pct > profile.max_dynamic_swing_pct:
        findings.append(
            Finding(
                rule_id="WOSC-T02",
                title="Peak-to-trough dynamic swing exceeds interconnection band",
                severity="error",
                domain="time",
                measured_value=dynamic_swing_pct,
                threshold_value=profile.max_dynamic_swing_pct,
                unit="% of mean MW",
                message=(
                    f"Power swings {dynamic_range_mw:.2f} MW ({min_mw:.2f} to {peak_mw:.2f} MW), "
                    f"equal to {dynamic_swing_pct:.1f}% of mean load ({mean_mw:.2f} MW) vs. "
                    f"{profile.max_dynamic_swing_pct:.1f}% limit."
                ),
                remediation=(
                    "Desynchronize checkpoint writes and AllReduce windows across independent "
                    "training jobs; avoid relying solely on energy-wasting idle padding."
                ),
            )
        )

    if crest_factor > profile.max_crest_factor:
        findings.append(
            Finding(
                rule_id="WOSC-T03",
                title="Elevated power crest factor",
                severity="warning",
                domain="time",
                measured_value=crest_factor,
                threshold_value=profile.max_crest_factor,
                unit="ratio",
                message=(
                    f"Crest factor is {crest_factor:.3f} (limit {profile.max_crest_factor:.3f}), "
                    "indicating spiky compute bursts relative to RMS draw."
                ),
                remediation="Stagger synchronized bursts or apply bounded GPU power-cap ramping.",
            )
        )

    if max_step_pct > profile.max_step_spike_pct:
        findings.append(
            Finding(
                rule_id="WOSC-T04",
                title="Abrupt single-interval load discontinuity",
                severity="warning",
                domain="time",
                measured_value=max_step_pct,
                threshold_value=profile.max_step_spike_pct,
                unit="% step",
                message=(
                    f"Single-sample step jump reached {max_step_pct:.2f}% of mean MW at "
                    f"t={max_step_ts:.3f} s (limit {profile.max_step_spike_pct:.2f}%)."
                ),
                remediation=(
                    "Stagger gang-scheduled job start/stop commands across sub-groups "
                    "and verify ride-through settings against abrupt trip cascades."
                ),
                timestamp_s=max_step_ts,
            )
        )

    summary: Dict[str, object] = {
        "sample_count": n,
        "duration_s": round(trace.duration_s, 4),
        "sample_rate_hz": round(trace.sample_rate_hz, 4),
        "mean_mw": round(mean_mw, 4),
        "rms_mw": round(rms_mw, 4),
        "min_mw": round(min_mw, 4),
        "peak_mw": round(peak_mw, 4),
        "dynamic_range_mw": round(dynamic_range_mw, 4),
        "dynamic_swing_pct": round(dynamic_swing_pct, 3),
        "crest_factor": round(crest_factor, 4),
        "max_ramp_up_mw_per_s": round(max_ramp_up, 4),
        "max_ramp_down_mw_per_s": round(max_ramp_down, 4),
        "max_abs_ramp_mw_per_s": round(max_abs_ramp, 4),
        "ramp_exceedance_count": ramp_exceedances,
        "max_step_pct": round(max_step_pct, 3),
    }
    return summary, findings
