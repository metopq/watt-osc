"""Stage 11 tests: Sparse-harmonic spectral phasor & jitter-robust minimax optimization."""

from __future__ import annotations

import math
import time
import unittest

from watt_osc.discovery import optimize_robust_minimax, optimize_spectral_phasor
from watt_osc.models import JobWaveform
from watt_osc.simulator import simulate_multi_job_cluster
from watt_osc.stagger import optimize_phase_stagger


class TestStage11Discovery(unittest.TestCase):
    def test_spectral_phasor_conserves_energy_and_suppresses_oscillations(self) -> None:
        cl = simulate_multi_job_cluster(job_count=8, duration_s=10.0, sample_rate_hz=25.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]

        res = optimize_spectral_phasor(jobs, sample_rate_hz=cl["sample_rate_hz"], search_steps=24, seed=42)
        self.assertEqual(res["method"], "spectral_phasor")
        self.assertAlmostEqual(res["energy_overhead_pct"], 0.0, places=5)
        self.assertGreater(res["reduction_pct"]["ac_rms"], 75.0)
        self.assertGreater(res["reduction_pct"]["peak_harmonic"], 80.0)

    def test_spectral_phasor_respects_precedence_dependencies(self) -> None:
        cl = simulate_multi_job_cluster(job_count=4, duration_s=8.0, sample_rate_hz=20.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
        deps = {jobs[2].job_id: jobs[1].job_id}
        res = optimize_spectral_phasor(jobs, sample_rate_hz=cl["sample_rate_hz"], dependencies=deps, seed=7)
        sched = {row["job_id"]: row["shift_samples"] for row in res["schedule"]}
        self.assertGreaterEqual(sched[jobs[2].job_id], sched[jobs[1].job_id])

    def test_spectral_phasor_faster_than_coordinate_descent(self) -> None:
        cl = simulate_multi_job_cluster(job_count=8, duration_s=10.0, sample_rate_hz=25.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]

        t0 = time.perf_counter()
        optimize_spectral_phasor(jobs, sample_rate_hz=cl["sample_rate_hz"], search_steps=24, seed=42)
        t_ph = time.perf_counter() - t0

        t1 = time.perf_counter()
        optimize_phase_stagger(jobs, sample_rate_hz=cl["sample_rate_hz"], search_steps=24, method="coordinate_descent")
        t_cd = time.perf_counter() - t1

        self.assertLess(t_ph, t_cd)

    def test_robust_minimax_bounds_jittered_worst_case(self) -> None:
        cl = simulate_multi_job_cluster(job_count=6, duration_s=8.0, sample_rate_hz=20.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]

        rob = optimize_robust_minimax(jobs, sample_rate_hz=cl["sample_rate_hz"], jitter_samples=2, scenarios=8, seed=42)
        self.assertEqual(rob["method"], "robust_minimax")
        self.assertAlmostEqual(rob["energy_overhead_pct"], 0.0, places=5)
        self.assertLess(rob["worst_case_jittered"]["ac_rms_mw"], rob["baseline"]["ac_rms_mw"])


if __name__ == "__main__":
    unittest.main()
