"""Upgrade 6 — Adaptive Self-Optimizing Scheduler (Meta-Optimizer).

Inspects workload structure (M, N, jitter requirement, time budget, and the analytical
polygon-inequality cancellation lower bound), selects the best valid solver, tunes
search depth to meet the wall-time budget, audits hard constraints, and falls back
automatically if any constraint is violated.
"""

from __future__ import annotations

import time
from typing import Dict, List, Optional

from .discovery import (
    compute_harmonic_cancellation_bound,
    optimize_robust_minimax,
    optimize_spectral_phasor,
)
from .models import JobWaveform
from .stagger import optimize_phase_stagger
from .tournament import _audit_constraints


class SelfOptimizingScheduler:
    """Budget-aware, constraint-verified meta-optimizer for multi-job phase scheduling."""

    def __init__(self, time_budget_ms: float = 100.0, jitter_samples: int = 0) -> None:
        self.time_budget_ms = max(5.0, float(time_budget_ms))
        self.jitter_samples = max(0, int(jitter_samples))
        self.history: List[Dict[str, object]] = []

    def optimize(
        self,
        jobs: List[JobWaveform],
        sample_rate_hz: float,
        dependencies: Optional[Dict[str, str]] = None,
        peak_cap_mw: Optional[float] = None,
        seed: int = 42,
    ) -> Dict[str, object]:
        t0 = time.perf_counter()
        m = len(jobs)
        n = len(jobs[0].power_mw) if jobs else 0

        # Step 1: Analytical lower-bound certificate before running iterative search
        bound = compute_harmonic_cancellation_bound(jobs, sample_rate_hz) if m >= 2 else {
            "exact_cancellation_possible": False,
            "irreducible_ac_rms_lower_bound_mw": 0.0,
        }

        # Step 2: Adaptive algorithm & hyperparameter selection based on workload & budget
        if m < 2:
            res = optimize_phase_stagger(jobs, sample_rate_hz, method="coordinate_descent", dependencies=dependencies, peak_cap_mw=peak_cap_mw)
            chosen = "single_job_hardware_fallback"
        elif self.jitter_samples > 0:
            steps = 16 if self.time_budget_ms < 80.0 else 24
            res = optimize_robust_minimax(
                jobs, sample_rate_hz, jitter_samples=self.jitter_samples, scenarios=6,
                search_steps=steps, dependencies=dependencies, peak_cap_mw=peak_cap_mw, seed=seed,
            )
            chosen = "robust_minimax"
        elif self.time_budget_ms <= 30.0 or m >= 12 or n >= 500:
            # Tight latency budget or large M/N -> O(K) spectral phasor
            steps = 16 if self.time_budget_ms <= 20.0 else 24
            res = optimize_spectral_phasor(
                jobs, sample_rate_hz, search_steps=steps, max_bins=12,
                dependencies=dependencies, peak_cap_mw=peak_cap_mw, seed=seed,
            )
            chosen = "spectral_phasor"
        else:
            # Standard budget -> simulated annealing (tournament winner on composite objective)
            steps = 24 if self.time_budget_ms >= 80.0 else 16
            res = optimize_phase_stagger(
                jobs, sample_rate_hz, search_steps=steps, method="simulated_annealing",
                dependencies=dependencies, peak_cap_mw=peak_cap_mw,
            )
            chosen = "simulated_annealing"

        # Step 3: Post-solve hard constraint audit & automatic fallback
        violations = _audit_constraints(jobs, res, sample_rate_hz, dependencies=dependencies, peak_cap_mw=peak_cap_mw) if m >= 2 else []
        fallback_used = False
        if violations and chosen != "coordinate_descent" and m >= 2:
            fb = optimize_phase_stagger(
                jobs, sample_rate_hz, search_steps=16, method="coordinate_descent",
                dependencies=dependencies, peak_cap_mw=peak_cap_mw,
            )
            fb_viols = _audit_constraints(jobs, fb, sample_rate_hz, dependencies=dependencies, peak_cap_mw=peak_cap_mw)
            if len(fb_viols) < len(violations):
                res = fb
                violations = fb_viols
                chosen = "coordinate_descent_fallback"
                fallback_used = True

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        meta = {
            "selected_strategy": chosen,
            "fallback_used": fallback_used,
            "elapsed_ms": round(elapsed_ms, 2),
            "time_budget_ms": self.time_budget_ms,
            "within_budget": elapsed_ms <= self.time_budget_ms,
            "constraint_violations": violations,
            "valid": len(violations) == 0,
            "analytical_lower_bound": bound,
        }
        self.history.append(meta)
        out = dict(res)
        out["meta_optimizer"] = meta
        return out
