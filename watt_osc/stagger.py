"""Engine 4 — Next-Generation Multi-Algorithm, Constrained Phase Optimization.

Supports:
  - Methods: `coordinate_descent`, `simulated_annealing`, `differential_evolution`, `auto`
  - Periodic (circular) AND non-periodic (steady-baseline padded) shift modes
  - Constraints: precedence dependencies (`depends_on`), `max_shift_s`, priority weights,
    and optional facility peak cap (`peak_cap_mw`)
  - Explicit hardware-required diagnosis when software staggering cannot satisfy constraints
    (e.g., single monolithic job M=1 or locked dependency chains).
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple

from .models import JobWaveform
from .spectral import compute_amplitude_spectrum


def _sum_shifted(jobs: List[JobWaveform], shifts: List[int], periodic: bool = True) -> List[float]:
    n = len(jobs[0].power_mw)
    total = [0.0] * n
    for job, shift in zip(jobs, shifts):
        wave = job.power_mw
        if periodic:
            s = shift % n
            for i in range(n):
                total[i] += wave[(i - s) % n]
        else:
            s = max(0, min(shift, n - 1))
            baseline = wave[0]
            for i in range(n):
                total[i] += wave[i - s] if i >= s else baseline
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


def _constraints_ok(
    jobs: List[JobWaveform],
    shifts: List[int],
    dependencies: Optional[Dict[str, str]] = None,
) -> bool:
    if not dependencies:
        return True
    idx_map = {j.job_id: i for i, j in enumerate(jobs)}
    for child, parent in dependencies.items():
        if child in idx_map and parent in idx_map:
            if shifts[idx_map[child]] < shifts[idx_map[parent]]:
                return False
    return True


def _objective(
    signal: List[float],
    dt: float,
    shifts: List[int],
    jobs: List[JobWaveform],
    peak_cap_mw: Optional[float] = None,
) -> Tuple[float, float, float]:
    """Multi-objective penalty: AC RMS + dynamic range + ramp rate + disruption + peak cap."""
    n = len(signal)
    mean = sum(signal) / n
    var = sum((x - mean) ** 2 for x in signal) / n
    rms_ac = math.sqrt(var)
    peak = max(signal)
    rng = peak - min(signal)
    max_ramp = 0.0
    if dt > 0:
        for i in range(1, n):
            r = abs(signal[i] - signal[i - 1]) / dt
            if r > max_ramp:
                max_ramp = r

    # Light disruption penalty weighted by job priority (keeps high-priority jobs minimally shifted)
    disruption = sum(abs(s) * dt * max(1, j.priority) for s, j in zip(shifts, jobs)) / max(1, len(jobs))
    cap_penalty = 0.0
    if peak_cap_mw is not None and peak > peak_cap_mw:
        cap_penalty = 25.0 * (peak - peak_cap_mw)

    score = rms_ac + 0.35 * rng + 0.05 * max_ramp + 0.02 * disruption + cap_penalty
    return score, rms_ac, max_ramp


def _coordinate_descent(
    jobs: List[JobWaveform],
    max_shifts: List[int],
    dt: float,
    search_steps: int,
    periodic: bool,
    dependencies: Optional[Dict[str, str]],
    peak_cap_mw: Optional[float],
) -> Tuple[List[int], float]:
    shifts = [0] * len(jobs)
    best_score, _, _ = _objective(_sum_shifted(jobs, shifts, periodic), dt, shifts, jobs, peak_cap_mw)

    for _ in range(3):
        improved = False
        for idx in range(1, len(jobs)):
            ms = max_shifts[idx]
            stride = max(1, ms // max(1, search_steps))
            cands = list(range(0, ms + 1, stride))
            if ms not in cands:
                cands.append(ms)
            trial = list(shifts)
            local_best = shifts[idx]
            local_score = best_score
            for c in cands:
                trial[idx] = c
                if not _constraints_ok(jobs, trial, dependencies):
                    continue
                sc, _, _ = _objective(_sum_shifted(jobs, trial, periodic), dt, trial, jobs, peak_cap_mw)
                if sc < local_score - 1e-9:
                    local_score = sc
                    local_best = c
                    improved = True
            shifts[idx] = local_best
            best_score = local_score
        if not improved:
            break
    return shifts, best_score


def _simulated_annealing(
    jobs: List[JobWaveform],
    max_shifts: List[int],
    dt: float,
    periodic: bool,
    dependencies: Optional[Dict[str, str]],
    peak_cap_mw: Optional[float],
    iterations: int = 240,
    seed: int = 42,
) -> Tuple[List[int], float]:
    rng = random.Random(seed)
    curr = [0] * len(jobs)
    curr_score, _, _ = _objective(_sum_shifted(jobs, curr, periodic), dt, curr, jobs, peak_cap_mw)
    best = list(curr)
    best_score = curr_score
    m = len(jobs)
    if m <= 1:
        return best, best_score

    t_start = max(1.0, curr_score * 0.25)
    t_end = 0.01
    for step in range(iterations):
        temp = t_start * ((t_end / t_start) ** (step / max(1, iterations - 1)))
        idx = rng.randint(1, m - 1)
        cand = list(curr)
        cand[idx] = rng.randint(0, max_shifts[idx])
        if not _constraints_ok(jobs, cand, dependencies):
            continue
        sc, _, _ = _objective(_sum_shifted(jobs, cand, periodic), dt, cand, jobs, peak_cap_mw)
        delta = sc - curr_score
        if delta < 0 or rng.random() < math.exp(-delta / max(1e-9, temp)):
            curr = cand
            curr_score = sc
            if sc < best_score - 1e-9:
                best = list(cand)
                best_score = sc
    return best, best_score


def _differential_evolution(
    jobs: List[JobWaveform],
    max_shifts: List[int],
    dt: float,
    periodic: bool,
    dependencies: Optional[Dict[str, str]],
    peak_cap_mw: Optional[float],
    pop_size: int = 16,
    generations: int = 25,
    seed: int = 42,
) -> Tuple[List[int], float]:
    rng = random.Random(seed)
    m = len(jobs)
    if m <= 1:
        s0 = [0] * m
        sc0, _, _ = _objective(_sum_shifted(jobs, s0, periodic), dt, s0, jobs, peak_cap_mw)
        return s0, sc0

    pop: List[List[int]] = [[0] * m]
    while len(pop) < pop_size:
        indiv = [0] + [rng.randint(0, max_shifts[i]) for i in range(1, m)]
        if _constraints_ok(jobs, indiv, dependencies):
            pop.append(indiv)
        else:
            pop.append([0] * m)

    scores = [_objective(_sum_shifted(jobs, ind, periodic), dt, ind, jobs, peak_cap_mw)[0] for ind in pop]
    f_mut = 0.7
    cr = 0.8

    for _ in range(generations):
        for i in range(pop_size):
            idxs = [k for k in range(pop_size) if k != i]
            a, b, c = rng.sample(idxs, 3)
            trial = list(pop[i])
            j_rand = rng.randint(1, m - 1)
            for j in range(1, m):
                if rng.random() < cr or j == j_rand:
                    val = int(round(pop[a][j] + f_mut * (pop[b][j] - pop[c][j])))
                    trial[j] = max(0, min(max_shifts[j], val))
            if not _constraints_ok(jobs, trial, dependencies):
                continue
            sc = _objective(_sum_shifted(jobs, trial, periodic), dt, trial, jobs, peak_cap_mw)[0]
            if sc < scores[i]:
                pop[i] = trial
                scores[i] = sc

    best_idx = min(range(pop_size), key=lambda k: scores[k])
    return pop[best_idx], scores[best_idx]


def optimize_phase_stagger(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    search_steps: int = 32,
    method: str = "auto",
    periodic: bool = True,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
) -> Dict[str, object]:
    """Optimize multi-job phase offsets under constraints.

    Explicitly flags `hardware_intervention_required` when M=1 or when software staggering
    cannot satisfy `peak_cap_mw`.
    """
    _validate_acyclic_dependencies(dependencies)
    if not jobs:
        raise ValueError("At least one job waveform is required.")
    n = len(jobs[0].power_mw)
    for j in jobs:
        if len(j.power_mw) != n:
            raise ValueError(f"Job '{j.job_id}' length {len(j.power_mw)} != {n}")

    dt = 1.0 / sample_rate_hz if sample_rate_hz > 0 else 1.0
    max_shifts = [
        min(n - 1, max(0, int(round(j.max_shift_s * sample_rate_hz)))) for j in jobs
    ]

    baseline_wave = _sum_shifted(jobs, [0] * len(jobs), periodic=periodic)
    base_score, base_rms, base_ramp = _objective(baseline_wave, dt, [0] * len(jobs), jobs, peak_cap_mw)
    base_range = max(baseline_wave) - min(baseline_wave)
    base_peak = max(baseline_wave)
    base_mean = sum(baseline_wave) / n

    chosen_method = method.lower()
    if len(jobs) == 1:
        best_shifts = [0]
        selected_algo = "single_job_infeasible_for_stagger"
    elif chosen_method == "coordinate_descent":
        best_shifts, _ = _coordinate_descent(jobs, max_shifts, dt, search_steps, periodic, dependencies, peak_cap_mw)
        selected_algo = "coordinate_descent"
    elif chosen_method == "simulated_annealing":
        best_shifts, _ = _simulated_annealing(jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw)
        selected_algo = "simulated_annealing"
    elif chosen_method == "differential_evolution":
        best_shifts, _ = _differential_evolution(jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw)
        selected_algo = "differential_evolution"
    elif chosen_method == "auto":
        cd_s, cd_sc = _coordinate_descent(jobs, max_shifts, dt, search_steps, periodic, dependencies, peak_cap_mw)
        sa_s, sa_sc = _simulated_annealing(jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw)
        de_s, de_sc = _differential_evolution(jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw)
        candidates = [
            ("coordinate_descent", cd_s, cd_sc),
            ("simulated_annealing", sa_s, sa_sc),
            ("differential_evolution", de_s, de_sc),
        ]
        selected_algo, best_shifts, _ = min(candidates, key=lambda item: item[2])
    else:
        raise ValueError(
            f"Unknown method '{method}'. Choose: auto, coordinate_descent, simulated_annealing, differential_evolution."
        )

    opt_wave = _sum_shifted(jobs, best_shifts, periodic=periodic)
    _, opt_rms, opt_ramp = _objective(opt_wave, dt, best_shifts, jobs, peak_cap_mw)
    opt_range = max(opt_wave) - min(opt_wave)
    opt_peak = max(opt_wave)
    opt_mean = sum(opt_wave) / n

    energy_overhead_pct = (
        0.0 if periodic else round(100.0 * (opt_mean - base_mean) / max(1e-9, base_mean), 4)
    )

    _, b_amps = compute_amplitude_spectrum(baseline_wave, sample_rate_hz)
    _, o_amps = compute_amplitude_spectrum(opt_wave, sample_rate_hz)
    base_peak_harm = max(b_amps[1:]) if len(b_amps) > 1 else 0.0
    opt_peak_harm = max(o_amps[1:]) if len(o_amps) > 1 else 0.0

    def _pct_reduction(before: float, after: float) -> float:
        if before <= 1e-12:
            return 0.0
        return round(100.0 * (before - after) / before, 2)

    hw_needed = (len(jobs) == 1) or (peak_cap_mw is not None and opt_peak > peak_cap_mw)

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
        "periodic_mode": periodic,
        "energy_overhead_pct": energy_overhead_pct,
        "method": selected_algo,
        "hardware_intervention_required": hw_needed,
        "feasibility_note": (
            "Single monolithic job cannot be phase-cancelled in software; use hardware BESS/supercaps."
            if len(jobs) == 1
            else (
                f"Optimized peak ({opt_peak:.2f} MW) still exceeds peak_cap_mw ({peak_cap_mw:.2f} MW); combine with BESS."
                if hw_needed
                else "Constraints satisfied cleanly via software phase desynchronization."
            )
        ),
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
