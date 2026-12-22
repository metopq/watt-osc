"""Stage 11: Sparse-harmonic spectral phasor optimization and jitter-robust minimax scheduling.

Prior Art Attribution:
- Phasor-based harmonic cancellation via phase shifting is well-established in power
  electronics (interleaved multi-phase VSCs, Yang et al. IET Power Electronics 2018,
  Gallo et al. 2025).
- This module adapts sparse-harmonic DFT phasor incremental updates (O(K) per move)
  and bounded timing-jitter minimax evaluation to heterogeneous AI training job
  power traces under shift and precedence constraints.
"""

from __future__ import annotations

import cmath
import math
import random
from typing import Dict, List, Optional, Tuple

from .models import JobWaveform
from .spectral import compute_amplitude_spectrum

def _apply_shifts(jobs: List[JobWaveform], shifts: List[int], periodic: bool = True) -> List[float]:
    n = len(jobs[0].power_mw)
    total = [0.0] * n
    for job, s in zip(jobs, shifts):
        w = job.power_mw
        if periodic:
            for i in range(n):
                total[i] += w[(i - s) % n]
        else:
            for i in range(n):
                idx = i - s
                total[i] += w[idx] if 0 <= idx < n else w[0]
    return total



def _validate_acyclic_dependencies(dependencies: Optional[Dict[str, str]]) -> None:
    if not dependencies:
        return
    for start in dependencies:
        visited = set()
        curr = start
        while curr in dependencies:
            if curr in visited:
                raise ValueError(f"Cyclic job dependency detected involving '{curr}'.")
            visited.add(curr)
            curr = dependencies[curr]


def _check_dependencies(jobs: List[JobWaveform], shifts: List[int], deps: Dict[str, str]) -> bool:
    idx_map = {j.job_id: i for i, j in enumerate(jobs)}
    for child, parent in deps.items():
        if child in idx_map and parent in idx_map:
            if shifts[idx_map[child]] < shifts[idx_map[parent]]:
                return False
    return True


def _eval_waveform(wave: List[float], sample_rate_hz: float) -> Dict[str, float]:
    n = len(wave)
    mean_w = sum(wave) / n
    peak_w = max(wave)
    min_w = min(wave)
    dyn = peak_w - min_w
    ac_rms = math.sqrt(sum((x - mean_w) ** 2 for x in wave) / n)
    dt = 1.0 / sample_rate_hz
    max_ramp = max((abs(wave[i] - wave[i - 1]) / dt for i in range(1, n)), default=0.0)
    _, amps = compute_amplitude_spectrum(wave, sample_rate_hz)
    peak_harm = max(amps[1:], default=0.0) if len(amps) > 1 else 0.0
    return {
        "mean_mw": round(mean_w, 4),
        "peak_mw": round(peak_w, 4),
        "dynamic_range_mw": round(dyn, 4),
        "ac_rms_mw": round(ac_rms, 4),
        "max_ramp_mw_per_s": round(max_ramp, 4),
        "peak_harmonic_mw": round(peak_harm, 4),
    }



def _dft_top_k_bins(
    jobs: List[JobWaveform],
    energy_capture: float = 0.99,
    max_bins: int = 16,
) -> Tuple[List[int], List[List[complex]]]:
    """Compute exact DFT coefficients for the top-K AC energy bins of the aggregate baseline."""
    n = len(jobs[0].power_mw)
    half = n // 2
    # Compute aggregate baseline to select dominant AC bins
    agg = [sum(j.power_mw[i] for j in jobs) for i in range(n)]
    mean_agg = sum(agg) / n
    centered = [x - mean_agg for x in agg]

    # Exact DFT on bins 1..half (handles arbitrary N without zero-padding distortion)
    bin_energies: List[Tuple[float, int]] = []
    two_pi_over_n = 2.0 * math.pi / n
    for k in range(1, half + 1):
        re = 0.0
        im = 0.0
        step = two_pi_over_n * k
        for t, val in enumerate(centered):
            ang = step * t
            re += val * math.cos(ang)
            im -= val * math.sin(ang)
        weight = 1.0 if (n % 2 == 0 and k == half) else 2.0
        bin_energies.append((weight * (re * re + im * im), k))

    bin_energies.sort(reverse=True)
    total_e = sum(e for e, _ in bin_energies)
    selected_bins: List[int] = []
    cum_e = 0.0
    for e, k in bin_energies:
        selected_bins.append(k)
        cum_e += e
        if len(selected_bins) >= max_bins or (total_e > 0.0 and cum_e / total_e >= energy_capture):
            break

    # Precompute per-job DFT coefficients ONLY at selected_bins: O(M * K * N)
    job_phasors: List[List[complex]] = []
    for job in jobs:
        jm = sum(job.power_mw) / n
        jc = [x - jm for x in job.power_mw]
        coeffs: List[complex] = []
        for k in selected_bins:
            re = 0.0
            im = 0.0
            step = two_pi_over_n * k
            for t, val in enumerate(jc):
                ang = step * t
                re += val * math.cos(ang)
                im -= val * math.sin(ang)
            coeffs.append(complex(re, im))
        job_phasors.append(coeffs)

    return selected_bins, job_phasors


def _phasor_ac_score(sum_phasors: List[complex], bin_weights: List[float], n: int) -> float:
    """Fast O(K) Parseval AC RMS + peak harmonic proxy from aggregate phasors."""
    energy = 0.0
    peak_amp = 0.0
    inv_n = 1.0 / n
    for ph, w in zip(sum_phasors, bin_weights):
        mag2 = ph.real * ph.real + ph.imag * ph.imag
        energy += w * mag2
        amp = w * math.sqrt(mag2) * inv_n
        if amp > peak_amp:
            peak_amp = amp
    ac_rms = math.sqrt(energy) * inv_n
    return ac_rms + 0.25 * peak_amp


def optimize_spectral_phasor(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    search_steps: int = 32,
    max_bins: int = 16,
    energy_capture: float = 0.99,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
    seed: int = 42,
) -> Dict[str, object]:
    """Sparse-harmonic O(K)-incremental phasor optimizer with exact time-domain verification."""
    _validate_acyclic_dependencies(dependencies)
    if len(jobs) < 2:
        raise ValueError("Need at least 2 jobs for phase optimization.")
    n = len(jobs[0].power_mw)
    if any(len(j.power_mw) != n for j in jobs):
        raise ValueError("All jobs must have equal trace length.")
    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive.")

    bins, job_phasors = _dft_top_k_bins(jobs, energy_capture=energy_capture, max_bins=max_bins)
    k_count = len(bins)
    half = n // 2
    bin_weights = [1.0 if (n % 2 == 0 and b == half) else 2.0 for b in bins]
    two_pi_over_n = 2.0 * math.pi / n

    # Precompute candidate shift grids per job (job 0 anchored at 0)
    cand_shifts: List[List[int]] = [[0]]
    for job in jobs[1:]:
        max_s = min(n - 1, max(0, int(round(job.max_shift_s * sample_rate_hz))))
        if max_s == 0:
            cand_shifts.append([0])
        else:
            step = max(1, max_s // max(1, search_steps))
            grid = list(range(0, max_s + 1, step))
            if grid[-1] != max_s:
                grid.append(max_s)
            cand_shifts.append(grid)

    # Precompute rotation tables rot[m][s_idx][k_idx] for O(K) incremental moves
    rot_cache: Dict[int, List[complex]] = {}

    def _get_rot(shift: int) -> List[complex]:
        if shift not in rot_cache:
            rot_cache[shift] = [cmath.exp(complex(0.0, -two_pi_over_n * b * shift)) for b in bins]
        return rot_cache[shift]

    shifts = [0] * len(jobs)
    # Initialize aggregate phasor sum at shifts = 0
    sum_ph = [sum(job_phasors[m][ki] for m in range(len(jobs))) for ki in range(k_count)]
    best_score = _phasor_ac_score(sum_ph, bin_weights, n)

    # Multi-pass O(K) coordinate sweep in phasor space
    for _pass in range(3):
        improved = False
        for m in range(1, len(jobs)):
            old_s = shifts[m]
            old_rot = _get_rot(old_s)
            # Remove job m's current contribution in O(K)
            base_ph = [sum_ph[ki] - job_phasors[m][ki] * old_rot[ki] for ki in range(k_count)]
            best_s = old_s
            best_local_score = best_score
            best_local_ph = sum_ph

            for cand_s in cand_shifts[m]:
                shifts[m] = cand_s
                if dependencies and not _check_dependencies(jobs, shifts, dependencies):
                    continue
                c_rot = _get_rot(cand_s)
                trial_ph = [base_ph[ki] + job_phasors[m][ki] * c_rot[ki] for ki in range(k_count)]
                sc = _phasor_ac_score(trial_ph, bin_weights, n)
                if sc < best_local_score - 1e-12:
                    best_local_score = sc
                    best_s = cand_s
                    best_local_ph = trial_ph

            shifts[m] = best_s
            sum_ph = best_local_ph
            if best_local_score < best_score - 1e-12:
                best_score = best_local_score
                improved = True
        if not improved:
            break

    # Simulated annealing refinement in O(K) phasor space to escape local minima
    rng = random.Random(seed)
    cur_shifts = list(shifts)
    cur_ph = list(sum_ph)
    cur_score = best_score
    best_shifts = list(shifts)

    temp = max(0.5, best_score * 0.25)
    for _ in range(max(120, len(jobs) * 20)):
        m = rng.randint(1, len(jobs) - 1)
        cand_s = rng.choice(cand_shifts[m])
        if cand_s == cur_shifts[m]:
            continue
        old_s = cur_shifts[m]
        cur_shifts[m] = cand_s
        if dependencies and not _check_dependencies(jobs, cur_shifts, dependencies):
            cur_shifts[m] = old_s
            continue
        old_rot = _get_rot(old_s)
        new_rot = _get_rot(cand_s)
        trial_ph = [
            cur_ph[ki] + job_phasors[m][ki] * (new_rot[ki] - old_rot[ki])
            for ki in range(k_count)
        ]
        sc = _phasor_ac_score(trial_ph, bin_weights, n)
        delta = sc - cur_score
        if delta < 0.0 or rng.random() < math.exp(-delta / max(temp, 1e-9)):
            cur_score = sc
            cur_ph = trial_ph
            if sc < best_score:
                best_score = sc
                best_shifts = list(cur_shifts)
        else:
            cur_shifts[m] = old_s
        temp *= 0.97

    # Exact time-domain verification on winning shift vector
    base_wave = _apply_shifts(jobs, [0] * len(jobs), periodic=True)
    opt_wave = _apply_shifts(jobs, best_shifts, periodic=True)
    base_m = _eval_waveform(base_wave, sample_rate_hz)
    opt_m = _eval_waveform(opt_wave, sample_rate_hz)

    hw_req = False
    if peak_cap_mw is not None and opt_m["peak_mw"] > peak_cap_mw:
        hw_req = True

    def _pct(b: float, a: float) -> float:
        return round((b - a) / b * 100.0, 2) if b > 1e-12 else 0.0

    return {
        "method": "spectral_phasor",
        "job_count": len(jobs),
        "sample_rate_hz": sample_rate_hz,
        "retained_harmonic_bins": k_count,
        "periodic_mode": True,
        "energy_overhead_pct": round(abs(opt_m["mean_mw"] - base_m["mean_mw"]) / max(base_m["mean_mw"], 1e-9) * 100.0, 6),
        "hardware_intervention_required": hw_req,
        "baseline": base_m,
        "optimized": opt_m,
        "reduction_pct": {
            "dynamic_range": _pct(base_m["dynamic_range_mw"], opt_m["dynamic_range_mw"]),
            "ac_rms": _pct(base_m["ac_rms_mw"], opt_m["ac_rms_mw"]),
            "max_ramp": _pct(base_m["max_ramp_mw_per_s"], opt_m["max_ramp_mw_per_s"]),
            "peak_harmonic": _pct(base_m["peak_harmonic_mw"], opt_m["peak_harmonic_mw"]),
        },
        "schedule": [
            {
                "job_id": j.job_id,
                "shift_samples": s,
                "shift_s": round(s / sample_rate_hz, 4),
                "max_allowed_shift_s": j.max_shift_s,
            }
            for j, s in zip(jobs, best_shifts)
        ],
    }


def optimize_robust_minimax(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    jitter_samples: int = 2,
    scenarios: int = 8,
    search_steps: int = 24,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
    seed: int = 42,
) -> Dict[str, object]:
    """Minimax phase optimizer minimizing worst-case objective under bounded timing jitter."""
    _validate_acyclic_dependencies(dependencies)
    if len(jobs) < 2:
        raise ValueError("Need at least 2 jobs for robust minimax optimization.")
    n = len(jobs[0].power_mw)
    rng = random.Random(seed)

    # Pre-generate deterministic bounded timing-jitter scenarios delta in [-jitter, +jitter]
    jitter_draws: List[List[int]] = [[0] * len(jobs)]
    for _ in range(max(1, scenarios)):
        jitter_draws.append([0] + [rng.randint(-jitter_samples, jitter_samples) for _ in range(len(jobs) - 1)])

    bins, job_phasors = _dft_top_k_bins(jobs, energy_capture=0.99, max_bins=12)
    k_count = len(bins)
    half = n // 2
    bin_weights = [1.0 if (n % 2 == 0 and b == half) else 2.0 for b in bins]
    two_pi_over_n = 2.0 * math.pi / n
    rot_cache: Dict[int, List[complex]] = {}

    def _get_rot(shift: int) -> List[complex]:
        s_mod = shift % n
        if s_mod not in rot_cache:
            rot_cache[s_mod] = [cmath.exp(complex(0.0, -two_pi_over_n * b * s_mod)) for b in bins]
        return rot_cache[s_mod]

    def _worst_case_phasor_score(shifts_vec: List[int]) -> float:
        worst = 0.0
        for draw in jitter_draws:
            sum_ph = [complex(0.0, 0.0)] * k_count
            for m, s in enumerate(shifts_vec):
                r = _get_rot(s + draw[m])
                jp = job_phasors[m]
                for ki in range(k_count):
                    sum_ph[ki] += jp[ki] * r[ki]
            sc = _phasor_ac_score(sum_ph, bin_weights, n)
            if sc > worst:
                worst = sc
        return worst

    cand_shifts: List[List[int]] = [[0]]
    for job in jobs[1:]:
        max_s = min(n - 1, max(0, int(round(job.max_shift_s * sample_rate_hz))))
        step = max(1, max_s // max(1, search_steps)) if max_s > 0 else 1
        grid = list(range(0, max_s + 1, step)) if max_s > 0 else [0]
        if max_s > 0 and grid[-1] != max_s:
            grid.append(max_s)
        cand_shifts.append(grid)

    # Start from spectral phasor nominal solution, then refine for minimax jitter robustness
    nom = optimize_spectral_phasor(jobs, sample_rate_hz, search_steps=search_steps, dependencies=dependencies, seed=seed)
    shifts = [int(row["shift_samples"]) for row in nom["schedule"]]
    best_worst = _worst_case_phasor_score(shifts)

    for _pass in range(2):
        improved = False
        for m in range(1, len(jobs)):
            old_s = shifts[m]
            best_s = old_s
            for cand_s in cand_shifts[m]:
                shifts[m] = cand_s
                if dependencies and not _check_dependencies(jobs, shifts, dependencies):
                    continue
                wc = _worst_case_phasor_score(shifts)
                if wc < best_worst - 1e-12:
                    best_worst = wc
                    best_s = cand_s
                    improved = True
            shifts[m] = best_s
        if not improved:
            break

    # Exact time-domain evaluation for nominal + worst-case jittered realization
    base_wave = _apply_shifts(jobs, [0] * len(jobs), periodic=True)
    opt_wave = _apply_shifts(jobs, shifts, periodic=True)
    base_m = _eval_waveform(base_wave, sample_rate_hz)
    opt_m = _eval_waveform(opt_wave, sample_rate_hz)

    worst_jittered_ac_rms = 0.0
    worst_jittered_peak = 0.0
    for draw in jitter_draws:
        pert = [(s + d) % n for s, d in zip(shifts, draw)]
        pm = _eval_waveform(_apply_shifts(jobs, pert, periodic=True), sample_rate_hz)
        if pm["ac_rms_mw"] > worst_jittered_ac_rms:
            worst_jittered_ac_rms = pm["ac_rms_mw"]
        if pm["peak_mw"] > worst_jittered_peak:
            worst_jittered_peak = pm["peak_mw"]

    hw_req = peak_cap_mw is not None and worst_jittered_peak > peak_cap_mw

    def _pct(b: float, a: float) -> float:
        return round((b - a) / b * 100.0, 2) if b > 1e-12 else 0.0

    return {
        "method": "robust_minimax",
        "job_count": len(jobs),
        "sample_rate_hz": sample_rate_hz,
        "jitter_samples": jitter_samples,
        "jitter_s": round(jitter_samples / sample_rate_hz, 4),
        "scenarios_evaluated": len(jitter_draws),
        "energy_overhead_pct": round(abs(opt_m["mean_mw"] - base_m["mean_mw"]) / max(base_m["mean_mw"], 1e-9) * 100.0, 6),
        "hardware_intervention_required": hw_req,
        "baseline": base_m,
        "optimized": opt_m,
        "worst_case_jittered": {
            "ac_rms_mw": round(worst_jittered_ac_rms, 4),
            "peak_mw": round(worst_jittered_peak, 4),
        },
        "reduction_pct": {
            "dynamic_range": _pct(base_m["dynamic_range_mw"], opt_m["dynamic_range_mw"]),
            "ac_rms": _pct(base_m["ac_rms_mw"], opt_m["ac_rms_mw"]),
            "max_ramp": _pct(base_m["max_ramp_mw_per_s"], opt_m["max_ramp_mw_per_s"]),
            "peak_harmonic": _pct(base_m["peak_harmonic_mw"], opt_m["peak_harmonic_mw"]),
        },
        "schedule": [
            {
                "job_id": j.job_id,
                "shift_samples": s,
                "shift_s": round(s / sample_rate_hz, 4),
                "max_allowed_shift_s": j.max_shift_s,
            }
            for j, s in zip(jobs, shifts)
        ],
    }


def compute_harmonic_cancellation_bound(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    max_bins: int = 16,
) -> Dict[str, object]:
    """Exact analytical lower bound on phase-cancellation residual via the complex polygon inequality.

    For each harmonic bin k, by the triangle inequality in C, if the largest job phasor
    exceeds the sum of all other job phasors (|P_max[k]| > sum_{m != max} |P_m[k]|),
    then exact cancellation at frequency k is mathematically impossible for ANY phase
    shifts, with exact irreducible residual amplitude:
        A_min[k] = max(0, |P_max[k]| - sum_{m != max} |P_m[k]|).
    """
    if len(jobs) < 2:
        raise ValueError("Need at least 2 jobs to compute harmonic cancellation bound.")
    n = len(jobs[0].power_mw)
    bins, job_phasors = _dft_top_k_bins(jobs, energy_capture=0.995, max_bins=max_bins)
    half = n // 2
    inv_n = 1.0 / n
    df = sample_rate_hz / n

    irreducible_bins: List[Dict[str, float]] = []
    min_energy_sum = 0.0
    for ki, b in enumerate(bins):
        mags = [abs(job_phasors[m][ki]) for m in range(len(jobs))]
        max_mag = max(mags)
        other_sum = sum(mags) - max_mag
        a_min = max(0.0, max_mag - other_sum)
        weight = 1.0 if (n % 2 == 0 and b == half) else 2.0
        min_energy_sum += weight * (a_min * a_min)
        if a_min > 1e-9:
            irreducible_bins.append(
                {
                    "frequency_hz": round(b * df, 4),
                    "irreducible_amplitude_mw": round(weight * a_min * inv_n, 4),
                    "dominant_job_share_pct": round(max_mag / max(sum(mags), 1e-12) * 100.0, 2),
                }
            )

    ac_rms_lb = math.sqrt(min_energy_sum) * inv_n
    return {
        "evaluated_bins": len(bins),
        "exact_cancellation_possible": len(irreducible_bins) == 0,
        "irreducible_ac_rms_lower_bound_mw": round(ac_rms_lb, 4),
        "irreducible_bins": irreducible_bins,
        "hardware_required_certificate": len(irreducible_bins) > 0,
    }
