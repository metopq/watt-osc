"""Engine 4 — Constrained Multi-Algorithm Workload Phase Desynchronization.

Supports:
  - Methods: `coordinate_descent`, `simulated_annealing`, `differential_evolution`,
    `spectral_phasor`, `auto`
  - Periodic (circular, exact energy conservation) AND causal non-periodic
    (linear start-delay with explicit idle-padding & tail-deferred energy accounting)
  - Hard constraints: DAG precedence (`depends_on`), `max_shift_s`, per-job `deadline_s`,
    cluster `gpu_budget`, priority weights, optional `peak_cap_mw`, and optional
    frequency-selective band penalty (`target_band_hz`)
  - Explicit hardware-required diagnosis when software staggering cannot satisfy constraints
    (single monolithic job M=1, infeasible peak cap, or infeasible GPU budget).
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
            baseline = job.idle_power_mw if job.idle_power_mw is not None else wave[0]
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
    dt: float = 1.0,
    periodic: bool = True,
    gpu_budget: Optional[int] = None,
) -> bool:
    if dependencies:
        idx_map = {j.job_id: i for i, j in enumerate(jobs)}
        for child, parent in dependencies.items():
            if child in idx_map and parent in idx_map:
                if shifts[idx_map[child]] < shifts[idx_map[parent]]:
                    return False

    n = len(jobs[0].power_mw)
    window_s = n * dt
    for job, s in zip(jobs, shifts):
        if job.deadline_s is not None and not periodic:
            if s * dt + window_s > job.deadline_s + 1e-9:
                return False

    if gpu_budget is not None and gpu_budget > 0:
        if periodic:
            if sum(max(0, j.gpu_count) for j in jobs) > gpu_budget:
                return False
        else:
            # Check peak concurrent GPU usage over the observation horizon
            for i in range(n):
                active_gpus = sum(max(0, j.gpu_count) for j, s in zip(jobs, shifts) if i >= s)
                if active_gpus > gpu_budget:
                    return False
    return True


def _band_peak_amplitude(signal: List[float], sample_rate_hz: float, target_band_hz: Tuple[float, float]) -> float:
    freqs, amps = compute_amplitude_spectrum(signal, sample_rate_hz)
    f_lo, f_hi = target_band_hz
    peak = 0.0
    for f, a in zip(freqs, amps):
        if f_lo <= f <= f_hi and a > peak:
            peak = a
    return peak


def _objective(
    signal: List[float],
    dt: float,
    shifts: List[int],
    jobs: List[JobWaveform],
    peak_cap_mw: Optional[float] = None,
    sample_rate_hz: float = 1.0,
    target_band_hz: Optional[Tuple[float, float]] = None,
    norm_scales: Optional[Tuple[float, float, float]] = None,
) -> Tuple[float, float, float]:
    """Dimensionless, scale-invariant multi-objective penalty (no mixed MW + MW/s + s addition)."""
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

    s_rms, s_rng, s_ramp = norm_scales if norm_scales is not None else (max(1e-9, rms_ac), max(1e-9, rng), max(1e-9, max_ramp))
    n_rms = rms_ac / max(1e-9, s_rms)
    n_rng = rng / max(1e-9, s_rng)
    n_ramp = max_ramp / max(1e-9, s_ramp)

    n_disruption = (
        sum(
            (abs(s) * dt / max(dt, j.max_shift_s)) * max(1, j.priority)
            for s, j in zip(shifts, jobs)
        )
        / max(1, len(jobs))
    )
    cap_penalty = 0.0
    if peak_cap_mw is not None and peak > peak_cap_mw:
        cap_penalty = 25.0 * (peak - peak_cap_mw) / max(1e-9, peak_cap_mw)

    band_penalty = 0.0
    if target_band_hz is not None and sample_rate_hz > 0:
        band_penalty = 2.0 * _band_peak_amplitude(signal, sample_rate_hz, target_band_hz) / max(1e-9, s_rms)

    score = 1.0 * n_rms + 0.35 * n_rng + 0.15 * n_ramp + 0.02 * n_disruption + cap_penalty + band_penalty
    return score, rms_ac, max_ramp


def _coordinate_descent(
    jobs: List[JobWaveform],
    max_shifts: List[int],
    dt: float,
    search_steps: int,
    periodic: bool,
    dependencies: Optional[Dict[str, str]],
    peak_cap_mw: Optional[float],
    gpu_budget: Optional[int],
    sample_rate_hz: float,
    target_band_hz: Optional[Tuple[float, float]],
    norm_scales: Optional[Tuple[float, float, float]] = None,
) -> Tuple[List[int], float]:
    shifts = [0] * len(jobs)
    best_score, _, _ = _objective(
        _sum_shifted(jobs, shifts, periodic), dt, shifts, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
    )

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
                if not _constraints_ok(jobs, trial, dependencies, dt, periodic, gpu_budget):
                    continue
                sc, _, _ = _objective(
                    _sum_shifted(jobs, trial, periodic), dt, trial, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
                )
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
    gpu_budget: Optional[int],
    sample_rate_hz: float,
    target_band_hz: Optional[Tuple[float, float]],
    norm_scales: Optional[Tuple[float, float, float]] = None,
    iterations: int = 240,
    seed: int = 42,
) -> Tuple[List[int], float]:
    rng = random.Random(seed)
    curr = [0] * len(jobs)
    curr_score, _, _ = _objective(
        _sum_shifted(jobs, curr, periodic), dt, curr, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
    )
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
        if not _constraints_ok(jobs, cand, dependencies, dt, periodic, gpu_budget):
            continue
        sc, _, _ = _objective(
            _sum_shifted(jobs, cand, periodic), dt, cand, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
        )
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
    gpu_budget: Optional[int],
    sample_rate_hz: float,
    target_band_hz: Optional[Tuple[float, float]],
    norm_scales: Optional[Tuple[float, float, float]] = None,
    pop_size: int = 16,
    generations: int = 25,
    seed: int = 42,
) -> Tuple[List[int], float]:
    rng = random.Random(seed)
    m = len(jobs)
    if m <= 1:
        s0 = [0] * m
        sc0, _, _ = _objective(
            _sum_shifted(jobs, s0, periodic), dt, s0, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
        )
        return s0, sc0

    pop: List[List[int]] = [[0] * m]
    while len(pop) < pop_size:
        indiv = [0] + [rng.randint(0, max_shifts[i]) for i in range(1, m)]
        if _constraints_ok(jobs, indiv, dependencies, dt, periodic, gpu_budget):
            pop.append(indiv)
        else:
            pop.append([0] * m)

    scores = [
        _objective(_sum_shifted(jobs, ind, periodic), dt, ind, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales)[0]
        for ind in pop
    ]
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
            if not _constraints_ok(jobs, trial, dependencies, dt, periodic, gpu_budget):
                continue
            sc = _objective(
                _sum_shifted(jobs, trial, periodic), dt, trial, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
            )[0]
            if sc < scores[i]:
                pop[i] = trial
                scores[i] = sc

    best_idx = min(range(pop_size), key=lambda k: scores[k])
    return pop[best_idx], scores[best_idx]


def _compute_energy_accounting(
    jobs: List[JobWaveform], shifts: List[int], dt: float, periodic: bool
) -> Dict[str, object]:
    """Exact energy accounting separating periodic conservation from causal boundary effects."""
    n = len(jobs[0].power_mw)
    sec_to_hr = dt / 3600.0
    base_mwh = sum(sum(j.power_mw) for j in jobs) * sec_to_hr
    if periodic:
        return {
            "baseline_energy_mwh": round(base_mwh, 6),
            "optimized_energy_mwh": round(base_mwh, 6),
            "idle_padding_energy_mwh": 0.0,
            "tail_deferred_energy_mwh": 0.0,
            "energy_overhead_pct": 0.0,
            "exact_energy_conserved": True,
            "accounting_basis": "periodic_circular_exact",
        }

    idle_mwh = 0.0
    tail_mwh = 0.0
    opt_mwh = 0.0
    for job, shift in zip(jobs, shifts):
        s = max(0, min(shift, n - 1))
        idle_p = job.idle_power_mw if job.idle_power_mw is not None else job.power_mw[0]
        idle_mwh += idle_p * s * sec_to_hr
        tail_mwh += sum(job.power_mw[n - s :]) * sec_to_hr if s > 0 else 0.0
        opt_mwh += (idle_p * s + sum(job.power_mw[: n - s])) * sec_to_hr

    # Net extra energy over full job completion = idle pre-launch wait energy (tail work still runs after horizon)
    overhead_pct = round(100.0 * idle_mwh / max(1e-12, base_mwh), 4)
    return {
        "baseline_energy_mwh": round(base_mwh, 6),
        "optimized_energy_mwh": round(opt_mwh, 6),
        "idle_padding_energy_mwh": round(idle_mwh, 6),
        "tail_deferred_energy_mwh": round(tail_mwh, 6),
        "energy_overhead_pct": overhead_pct,
        "exact_energy_conserved": abs(idle_mwh) < 1e-12 and abs(tail_mwh) < 1e-12,
        "accounting_basis": "causal_linear_horizon",
    }


def optimize_phase_stagger(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    search_steps: int = 32,
    method: str = "auto",
    periodic: bool = True,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
    gpu_budget: Optional[int] = None,
    target_band_hz: Optional[Tuple[float, float]] = None,
) -> Dict[str, object]:
    """Optimize multi-job phase offsets under physical, deadline, GPU, and DAG constraints.

    Explicitly flags `hardware_intervention_required` when M=1 or when software staggering
    cannot satisfy `peak_cap_mw` or `gpu_budget`.
    """
    _validate_acyclic_dependencies(dependencies)
    if not jobs:
        raise ValueError("At least one job waveform is required.")
    n = len(jobs[0].power_mw)
    for j in jobs:
        if len(j.power_mw) != n:
            raise ValueError(f"Job '{j.job_id}' length {len(j.power_mw)} != {n}")

    dt = 1.0 / sample_rate_hz if sample_rate_hz > 0 else 1.0
    window_s = n * dt
    max_shifts: List[int] = []
    for j in jobs:
        ms = min(n - 1, max(0, int(round(j.max_shift_s * sample_rate_hz))))
        if j.deadline_s is not None and not periodic:
            slack_s = max(0.0, j.deadline_s - window_s)
            ms = min(ms, int(math.floor(slack_s * sample_rate_hz + 1e-9)))
        max_shifts.append(ms)

    baseline_wave = _sum_shifted(jobs, [0] * len(jobs), periodic=periodic)
    base_range = max(baseline_wave) - min(baseline_wave)
    _, base_rms, base_ramp = _objective(
        baseline_wave, dt, [0] * len(jobs), jobs, peak_cap_mw, sample_rate_hz, target_band_hz, None
    )
    norm_scales = (max(1e-9, base_rms), max(1e-9, base_range), max(1e-9, base_ramp))
    base_score, _, _ = _objective(
        baseline_wave, dt, [0] * len(jobs), jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
    )
    base_peak = max(baseline_wave)
    base_mean = sum(baseline_wave) / n

    chosen_method = method.lower()
    if len(jobs) == 1:
        best_shifts = [0]
        selected_algo = "single_job_infeasible_for_stagger"
    elif chosen_method == "spectral_phasor" and periodic:
        from .discovery import optimize_spectral_phasor

        sp = optimize_spectral_phasor(jobs, sample_rate_hz, dependencies=dependencies)
        best_shifts = [int(x) for x in [s["shift_samples"] for s in sp["schedule"]]]
        if not _constraints_ok(jobs, best_shifts, dependencies, dt, periodic, gpu_budget):
            best_shifts, _ = _coordinate_descent(
                jobs, max_shifts, dt, search_steps, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
            )
            selected_algo = "coordinate_descent_fallback"
        else:
            selected_algo = "spectral_phasor"
    elif chosen_method == "coordinate_descent":
        best_shifts, _ = _coordinate_descent(
            jobs, max_shifts, dt, search_steps, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        selected_algo = "coordinate_descent"
    elif chosen_method == "simulated_annealing":
        best_shifts, _ = _simulated_annealing(
            jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        selected_algo = "simulated_annealing"
    elif chosen_method == "differential_evolution":
        best_shifts, _ = _differential_evolution(
            jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        selected_algo = "differential_evolution"
    elif chosen_method == "auto":
        cd_s, cd_sc = _coordinate_descent(
            jobs, max_shifts, dt, search_steps, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        sa_s, sa_sc = _simulated_annealing(
            jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        de_s, de_sc = _differential_evolution(
            jobs, max_shifts, dt, periodic, dependencies, peak_cap_mw, gpu_budget, sample_rate_hz, target_band_hz, norm_scales
        )
        candidates = [
            ("coordinate_descent", cd_s, cd_sc),
            ("simulated_annealing", sa_s, sa_sc),
            ("differential_evolution", de_s, de_sc),
        ]
        selected_algo, best_shifts, _ = min(candidates, key=lambda item: item[2])
    else:
        raise ValueError(
            f"Unknown method '{method}'. Choose: auto, coordinate_descent, simulated_annealing, differential_evolution, spectral_phasor."
        )

    opt_wave = _sum_shifted(jobs, best_shifts, periodic=periodic)
    _, opt_rms, opt_ramp = _objective(
        opt_wave, dt, best_shifts, jobs, peak_cap_mw, sample_rate_hz, target_band_hz, norm_scales
    )
    opt_range = max(opt_wave) - min(opt_wave)
    opt_peak = max(opt_wave)
    opt_mean = sum(opt_wave) / n

    energy_accounting = _compute_energy_accounting(jobs, best_shifts, dt, periodic)
    energy_overhead_pct = float(energy_accounting["energy_overhead_pct"])

    _, b_amps = compute_amplitude_spectrum(baseline_wave, sample_rate_hz)
    _, o_amps = compute_amplitude_spectrum(opt_wave, sample_rate_hz)
    base_peak_harm = max(b_amps[1:]) if len(b_amps) > 1 else 0.0
    opt_peak_harm = max(o_amps[1:]) if len(o_amps) > 1 else 0.0

    def _pct_reduction(before: float, after: float) -> float:
        if before <= 1e-12:
            return 0.0
        return round(100.0 * (before - after) / before, 2)

    constraints_satisfied = _constraints_ok(jobs, best_shifts, dependencies, dt, periodic, gpu_budget)
    hw_needed = (len(jobs) == 1) or (peak_cap_mw is not None and opt_peak > peak_cap_mw) or (not constraints_satisfied)

    schedule = [
        {
            "job_id": job.job_id,
            "rack_group": job.rack_group,
            "priority": job.priority,
            "gpu_count": job.gpu_count,
            "deadline_s": job.deadline_s,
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
        "energy_accounting": energy_accounting,
        "method": selected_algo,
        "constraints_satisfied": constraints_satisfied,
        "hardware_intervention_required": hw_needed,
        "feasibility_note": (
            "Single monolithic job cannot be phase-cancelled in software; use hardware BESS/supercaps."
            if len(jobs) == 1
            else (
                "Cluster GPU budget or deadline constraint could not be satisfied by phase shifting alone."
                if not constraints_satisfied
                else (
                    f"Optimized peak ({opt_peak:.2f} MW) still exceeds peak_cap_mw ({peak_cap_mw:.2f} MW); combine with BESS."
                    if hw_needed
                    else "Constraints satisfied cleanly via software phase desynchronization."
                )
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
