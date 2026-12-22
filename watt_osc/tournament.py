"""Stage 13: Independent Algorithm Tournament with strict hard-constraint rejection."""

from __future__ import annotations

import math
import random
import statistics
import time
import tracemalloc
from typing import Dict, List, Optional, Sequence

from .discovery import _apply_shifts, _check_dependencies, _eval_waveform, _validate_acyclic_dependencies, optimize_robust_minimax, optimize_spectral_phasor
from .models import JobWaveform
from .stagger import optimize_phase_stagger


def _composite_objective(m: Dict[str, float], ref: Optional[Dict[str, float]] = None) -> float:
    """Dimensionless baseline-normalized composite objective (no mixed MW + MW/s addition)."""
    r = ref if ref is not None else m
    return (
        m["ac_rms_mw"] / max(1e-9, r["ac_rms_mw"])
        + 0.35 * (m["dynamic_range_mw"] / max(1e-9, r["dynamic_range_mw"]))
        + 0.15 * (m["max_ramp_mw_per_s"] / max(1e-9, r["max_ramp_mw_per_s"]))
        + 0.25 * (m["peak_harmonic_mw"] / max(1e-9, r["peak_harmonic_mw"]))
    )


def optimize_genetic_algorithm(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    search_steps: int = 20,
    pop_size: int = 16,
    generations: int = 12,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
    seed: int = 42,
) -> Dict[str, object]:
    """Elitist Genetic Algorithm phase optimizer with strict dependency and shift-bound enforcement."""
    _validate_acyclic_dependencies(dependencies)
    if len(jobs) < 2:
        raise ValueError("Need at least 2 jobs for genetic optimization.")
    n = len(jobs[0].power_mw)
    rng = random.Random(seed)

    max_shifts = [0] + [min(n - 1, max(0, int(round(j.max_shift_s * sample_rate_hz)))) for j in jobs[1:]]

    def _random_feasible() -> List[int]:
        for _ in range(50):
            cand = [0] + [rng.randint(0, ms) for ms in max_shifts[1:]]
            if not dependencies or _check_dependencies(jobs, cand, dependencies):
                return cand
        return [0] * len(jobs)

    def _score(cand: List[int]) -> float:
        if dependencies and not _check_dependencies(jobs, cand, dependencies):
            return 1e18
        m = _eval_waveform(_apply_shifts(jobs, cand, periodic=True), sample_rate_hz)
        pen = 1000.0 * max(0.0, m["peak_mw"] - peak_cap_mw) if peak_cap_mw is not None else 0.0
        return _composite_objective(m, _base_m) + pen

    _base_m = _eval_waveform(_apply_shifts(jobs, [0] * len(jobs), periodic=True), sample_rate_hz)
    pop = [[0] * len(jobs)] + [_random_feasible() for _ in range(pop_size - 1)]
    scores = [_score(ind) for ind in pop]

    for _gen in range(generations):
        ranked = sorted(zip(scores, pop), key=lambda x: x[0])
        new_pop = [list(ranked[0][1]), list(ranked[1][1])]  # Elitism (top 2)
        while len(new_pop) < pop_size:
            # Binary tournament selection
            p1 = min(rng.sample(ranked, 3), key=lambda x: x[0])[1]
            p2 = min(rng.sample(ranked, 3), key=lambda x: x[0])[1]
            child = [0] + [p1[i] if rng.random() < 0.5 else p2[i] for i in range(1, len(jobs))]
            # Mutation
            for i in range(1, len(jobs)):
                if rng.random() < 0.25 and max_shifts[i] > 0:
                    step = max(1, max_shifts[i] // max(1, search_steps))
                    delta = rng.choice([-step, step])
                    child[i] = max(0, min(max_shifts[i], child[i] + delta))
            if dependencies and not _check_dependencies(jobs, child, dependencies):
                child = list(p1)
            new_pop.append(child)
        pop = new_pop
        scores = [_score(ind) for ind in pop]

    best_idx = min(range(len(pop)), key=lambda i: scores[i])
    best_shifts = pop[best_idx]
    base_m = _eval_waveform(_apply_shifts(jobs, [0] * len(jobs), periodic=True), sample_rate_hz)
    opt_m = _eval_waveform(_apply_shifts(jobs, best_shifts, periodic=True), sample_rate_hz)

    def _pct(b: float, a: float) -> float:
        return round((b - a) / b * 100.0, 2) if b > 1e-12 else 0.0

    return {
        "method": "genetic_algorithm",
        "job_count": len(jobs),
        "sample_rate_hz": sample_rate_hz,
        "periodic_mode": True,
        "energy_overhead_pct": round(abs(opt_m["mean_mw"] - base_m["mean_mw"]) / max(base_m["mean_mw"], 1e-9) * 100.0, 6),
        "hardware_intervention_required": peak_cap_mw is not None and opt_m["peak_mw"] > peak_cap_mw,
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


def _audit_constraints(
    jobs: List[JobWaveform],
    result: Dict[str, object],
    sample_rate_hz: float,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
) -> List[str]:
    violations: List[str] = []
    sched = result["schedule"]
    shifts = [int(row["shift_samples"]) for row in sched]

    for j, row in zip(jobs, sched):
        if float(row["shift_s"]) > j.max_shift_s + 1e-4 or int(row["shift_samples"]) < 0:
            violations.append(f"shift_bound_violation:{j.job_id}")

    if dependencies and not _check_dependencies(jobs, shifts, dependencies):
        violations.append("dependency_precedence_violation")

    if float(result.get("energy_overhead_pct", 0.0)) > 0.05:
        violations.append("energy_conservation_violation")

    if peak_cap_mw is not None and float(result["optimized"]["peak_mw"]) > peak_cap_mw + 1e-6:
        violations.append(f"peak_cap_violation:{result['optimized']['peak_mw']}>{peak_cap_mw}")

    return violations


def run_algorithm_tournament(
    jobs: List[JobWaveform],
    sample_rate_hz: float,
    dependencies: Optional[Dict[str, str]] = None,
    peak_cap_mw: Optional[float] = None,
    search_steps: int = 20,
    seeds: Sequence[int] = (0, 1, 2),
) -> Dict[str, object]:
    """Run all 6 independent algorithms under identical constraints and select best VALID winner."""
    baseline_ref = _eval_waveform(_apply_shifts(jobs, [0] * len(jobs), periodic=True), sample_rate_hz)
    _validate_acyclic_dependencies(dependencies)

    runners = [
        ("coordinate_descent", lambda s: optimize_phase_stagger(jobs, sample_rate_hz, search_steps=search_steps, method="coordinate_descent", dependencies=dependencies, peak_cap_mw=peak_cap_mw)),
        ("simulated_annealing", lambda s: optimize_phase_stagger(jobs, sample_rate_hz, search_steps=search_steps, method="simulated_annealing", dependencies=dependencies, peak_cap_mw=peak_cap_mw)),
        ("differential_evolution", lambda s: optimize_phase_stagger(jobs, sample_rate_hz, search_steps=search_steps, method="differential_evolution", dependencies=dependencies, peak_cap_mw=peak_cap_mw)),
        ("genetic_algorithm", lambda s: optimize_genetic_algorithm(jobs, sample_rate_hz, search_steps=search_steps, dependencies=dependencies, peak_cap_mw=peak_cap_mw, seed=s)),
        ("spectral_phasor", lambda s: optimize_spectral_phasor(jobs, sample_rate_hz, search_steps=search_steps, dependencies=dependencies, peak_cap_mw=peak_cap_mw, seed=s)),
        ("robust_minimax", lambda s: optimize_robust_minimax(jobs, sample_rate_hz, jitter_samples=2, scenarios=6, search_steps=search_steps, dependencies=dependencies, peak_cap_mw=peak_cap_mw, seed=s)),
    ]

    entries: List[Dict[str, object]] = []
    for name, fn in runners:
        objs: List[float] = []
        times_ms: List[float] = []
        peak_kb_list: List[float] = []
        ac_reds: List[float] = []
        harm_reds: List[float] = []
        all_violations: List[str] = []

        for seed in seeds:
            tracemalloc.start()
            t0 = time.perf_counter()
            res = fn(seed)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            _, peak_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            viols = _audit_constraints(jobs, res, sample_rate_hz, dependencies=dependencies, peak_cap_mw=peak_cap_mw)
            all_violations.extend(viols)
            b, o = res["baseline"], res["optimized"]
            objs.append(_composite_objective(o, baseline_ref))
            times_ms.append(dt_ms)
            peak_kb_list.append(peak_bytes / 1024.0)
            ac_reds.append((b["ac_rms_mw"] - o["ac_rms_mw"]) / max(b["ac_rms_mw"], 1e-9) * 100.0)
            harm_reds.append((b["peak_harmonic_mw"] - o["peak_harmonic_mw"]) / max(b["peak_harmonic_mw"], 1e-9) * 100.0)

        valid = len(all_violations) == 0
        entries.append(
            {
                "algorithm": name,
                "valid": valid,
                "constraint_violations": sorted(set(all_violations)),
                "mean_objective": round(statistics.mean(objs), 4),
                "std_objective": round(statistics.stdev(objs) if len(objs) > 1 else 0.0, 4),
                "mean_ac_rms_reduction_pct": round(statistics.mean(ac_reds), 2),
                "mean_peak_harmonic_reduction_pct": round(statistics.mean(harm_reds), 2),
                "mean_time_ms": round(statistics.mean(times_ms), 2),
                "peak_memory_kb": round(max(peak_kb_list), 2),
            }
        )

    valid_entries = [e for e in entries if e["valid"]]
    valid_entries.sort(key=lambda e: (e["mean_objective"], e["mean_time_ms"]))
    winner = valid_entries[0]["algorithm"] if valid_entries else None

    return {
        "job_count": len(jobs),
        "sample_rate_hz": sample_rate_hz,
        "seeds": list(seeds),
        "winner": winner,
        "valid_algorithm_count": len(valid_entries),
        "rejected_algorithm_count": len(entries) - len(valid_entries),
        "rankings": entries,
    }
