"""Zero-waste phase-desynchronization optimizer (destructive harmonic cancellation)."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .models import JobWaveform
from .spectral import compute_amplitude_spectrum


def _sum_shifted(jobs: List[JobWaveform], shifts: List[int]) -> List[float]:
    n = len(jobs[0].power_mw)
    total = [0.0] * n
    for job, shift in zip(jobs, shifts):
        wave = job.power_mw
        s = shift % n
        for i in range(n):
            total[i] += wave[(i - s) % n]
    return total


def _objective(signal: List[float], dt: float) -> Tuple[float, float, float]:
    """Composite penalty: AC variance + max |dP/dt| + peak-to-trough range."""
    n = len(signal)
    mean = sum(signal) / n
    var = sum((x - mean) ** 2 for x in signal) / n
    rms_ac = math.sqrt(var)
    rng = max(signal) - min(signal)
    max_ramp = 0.0
    if dt > 0:
        for i in range(1, n):
            r = abs(signal[i] - signal[i - 1]) / dt
            if r > max_ramp:
                max_ramp = r
    # Normalized weighted objective combining oscillation energy, swing, and slew rate
    score = rms_ac + 0.35 * rng + 0.05 * max_ramp
    return score, rms_ac, max_ramp


def optimize_phase_stagger(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    search_steps: int = 32,
) -> Dict[str, object]:
    """Find circular phase shifts (zero wasted compute MWh) that cancel aggregate harmonics.

    Uses greedy coordinate descent followed by a refinement pass over bounded
    shift windows per job. Unlike dummy-kernel valley filling (Oracle AET) or
    minimum-power floor clamping (hardware smoothing), total energy consumed
    remains strictly constant (0.0% wasted MWh).
    """
    if not jobs:
        raise ValueError("At least one job waveform is required.")
    n = len(jobs[0].power_mw)
    for j in jobs:
        if len(j.power_mw) != n:
            raise ValueError(f"Job '{j.job_id}' length {len(j.power_mw)} != {n}")

    dt = 1.0 / sample_rate_hz if sample_rate_hz > 0 else 1.0
    baseline_wave = _sum_shifted(jobs, [0] * len(jobs))
    base_score, base_rms, base_ramp = _objective(baseline_wave, dt)
    base_range = max(baseline_wave) - min(baseline_wave)
    base_peak = max(baseline_wave)
    base_mean = sum(baseline_wave) / n

    # Job 0 stays anchored at 0.0 s for minimum scheduling churn.
    best_shifts = [0] * len(jobs)
    best_score = base_score

    # Two passes of coordinate descent
    for _pass in range(2):
        improved = False
        for idx in range(1, len(jobs)):
            job = jobs[idx]
            max_shift_samples = min(n - 1, max(1, int(round(job.max_shift_s * sample_rate_hz))))
            stride = max(1, max_shift_samples // max(1, search_steps))
            candidates = list(range(0, max_shift_samples + 1, stride))
            if max_shift_samples not in candidates:
                candidates.append(max_shift_samples)

            local_best_shift = best_shifts[idx]
            local_best_score = best_score
            trial = list(best_shifts)
            for cand in candidates:
                trial[idx] = cand
                wave = _sum_shifted(jobs, trial)
                score, _, _ = _objective(wave, dt)
                if score < local_best_score - 1e-9:
                    local_best_score = score
                    local_best_shift = cand
                    improved = True

            best_shifts[idx] = local_best_shift
            best_score = local_best_score
        if not improved:
            break

    opt_wave = _sum_shifted(jobs, best_shifts)
    _, opt_rms, opt_ramp = _objective(opt_wave, dt)
    opt_range = max(opt_wave) - min(opt_wave)
    opt_peak = max(opt_wave)
    opt_mean = sum(opt_wave) / n

    # Compute spectral peak reduction
    b_freqs, b_amps = compute_amplitude_spectrum(baseline_wave, sample_rate_hz)
    _, o_amps = compute_amplitude_spectrum(opt_wave, sample_rate_hz)
    base_peak_harm = max(b_amps[1:]) if len(b_amps) > 1 else 0.0
    opt_peak_harm = max(o_amps[1:]) if len(o_amps) > 1 else 0.0

    def _pct_reduction(before: float, after: float) -> float:
        if before <= 1e-12:
            return 0.0
        return round(100.0 * (before - after) / before, 2)

    schedule = [
        {
            "job_id": job.job_id,
            "rack_group": job.rack_group,
            "priority": job.priority,
            "shift_samples": shift,
            "shift_s": round(shift * dt, 4),
            "max_allowed_shift_s": job.max_shift_s,
        }
        for job, shift in zip(jobs, best_shifts)
    ]

    return {
        "job_count": len(jobs),
        "sample_rate_hz": round(sample_rate_hz, 4),
        "energy_overhead_pct": 0.0,
        "method": "destructive_phase_interference_coordinate_descent",
        "baseline": {
            "mean_mw": round(base_mean, 4),
            "peak_mw": round(base_peak, 4),
            "dynamic_range_mw": round(base_range, 4),
            "ac_rms_mw": round(base_rms, 4),
            "max_ramp_mw_per_s": round(base_ramp, 4),
            "peak_harmonic_mw": round(base_peak_harm, 4),
        },
        "optimized": {
            "mean_mw": round(opt_mean, 4),
            "peak_mw": round(opt_peak, 4),
            "dynamic_range_mw": round(opt_range, 4),
            "ac_rms_mw": round(opt_rms, 4),
            "max_ramp_mw_per_s": round(opt_ramp, 4),
            "peak_harmonic_mw": round(opt_peak_harm, 4),
        },
        "reduction_pct": {
            "peak_mw": _pct_reduction(base_peak, opt_peak),
            "dynamic_range_mw": _pct_reduction(base_range, opt_range),
            "ac_rms_mw": _pct_reduction(base_rms, opt_rms),
            "max_ramp_mw_per_s": _pct_reduction(base_ramp, opt_ramp),
            "peak_harmonic_mw": _pct_reduction(base_peak_harm, opt_peak_harm),
        },
        "schedule": schedule,
        "baseline_waveform_mw": [round(x, 4) for x in baseline_wave],
        "optimized_waveform_mw": [round(x, 4) for x in opt_wave],
    }
