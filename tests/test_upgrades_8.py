"""Automated verification suite for all 8 integrated upgrades (v2.2.0)."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path

from watt_osc.adversarial import run_adversarial_suite
from watt_osc.competitor_bench import emulate_competitor_approaches
from watt_osc.discovery import compute_harmonic_cancellation_bound, optimize_spectral_phasor
from watt_osc.models import JobWaveform
from watt_osc.multi_campus import CampusNode, CampusWorkload, optimize_multi_campus_placement
from watt_osc.research_engine import run_ablation_harmonic_bins, run_hypothesis_experiment
from watt_osc.scientific_audit import run_scientific_audit
from watt_osc.self_optimizer import SelfOptimizingScheduler
from watt_osc.simulator import simulate_multi_job_cluster
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.validation_pipeline import load_fingrid_csv, run_validation_pipeline

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestAllEightUpgrades(unittest.TestCase):
    def test_u1_autonomous_research_engine_and_ablation(self) -> None:
        exp = run_hypothesis_experiment(
            hypothesis_id="H-PHASOR-SPEED",
            description="Sparse-harmonic spectral_phasor is >=1.5x faster than coordinate_descent with comparable AC RMS.",
            baseline_fn=lambda jobs, fs, s: optimize_phase_stagger(jobs, fs, search_steps=20, method="coordinate_descent"),
            candidate_fn=lambda jobs, fs, s: optimize_spectral_phasor(jobs, fs, search_steps=20, seed=s),
            job_counts=(4, 8),
            seeds=(0, 1),
        )
        self.assertEqual(exp["verdict"], "SUPPORTED")
        self.assertGreater(exp["overall_speedup_x"], 1.5)

        abl = run_ablation_harmonic_bins(job_count=6, bin_counts=(2, 4, 8))
        self.assertEqual(len(abl), 3)

    def test_u2_mathematical_polygon_lower_bound_certificate(self) -> None:
        fs = 20.0
        n = 100
        # Balanced 4 identical jobs -> exact cancellation IS mathematically possible (lower bound == 0)
        wave_eq = [25.0 + 10.0 * math.sin(2.0 * math.pi * 1.0 * i / fs) for i in range(n)]
        eq_jobs = [JobWaveform(f"eq-{k}", wave_eq, 2.0) for k in range(4)]
        b_eq = compute_harmonic_cancellation_bound(eq_jobs, fs)
        self.assertTrue(b_eq["exact_cancellation_possible"])
        self.assertAlmostEqual(b_eq["irreducible_ac_rms_lower_bound_mw"], 0.0, places=6)

        # Unbalanced: Job 0 has 30 MW amplitude, Jobs 1-2 have 5 MW each -> |30| > |5|+|5|, irreducible = 20 MW!
        w_big = [50.0 + 30.0 * math.sin(2.0 * math.pi * 1.0 * i / fs) for i in range(n)]
        w_sm = [10.0 + 5.0 * math.sin(2.0 * math.pi * 1.0 * i / fs) for i in range(n)]
        unbal = [JobWaveform("big", w_big, 2.0), JobWaveform("s1", w_sm, 2.0), JobWaveform("s2", w_sm, 2.0)]
        b_un = compute_harmonic_cancellation_bound(unbal, fs)
        self.assertFalse(b_un["exact_cancellation_possible"])
        self.assertTrue(b_un["hardware_required_certificate"])
        # Residual 20 MW peak sine -> RMS = 20 / sqrt(2) = 14.1421 MW
        self.assertAlmostEqual(b_un["irreducible_ac_rms_lower_bound_mw"], 20.0 / math.sqrt(2.0), places=2)

    def test_u3_competitor_methodology_emulation(self) -> None:
        comp = emulate_competitor_approaches()
        self.assertTrue(comp["telemetry_observability"]["watt_osc_50hz_dfr"]["detected_14_7hz_mode"])
        self.assertTrue(comp["telemetry_observability"]["it_scraper_1hz_emulation"]["aliasing_blind_spot"])
        self.assertGreater(
            comp["mitigation_paradigms"]["watt_osc_stagger_plus_residual_bess"]["capex_saved_vs_hw_only_usd"],
            0.0,
        )
        self.assertGreater(
            comp["mitigation_paradigms"]["dummy_kernel_floor_clamping"]["annual_wasted_electricity_usd"],
            0.0,
        )

    def test_u4_executable_adversarial_suite_passes_all_checks(self) -> None:
        res = run_adversarial_suite()
        self.assertTrue(res["all_passed"], f"Adversarial failures: {res}")
        self.assertEqual(res["passed_checks"], res["total_checks"])

    def test_u5_real_world_fingrid_csv_adapter_and_nyquist_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fingrid_sample.csv"
            lines = ["timestamp,frequency_hz"] + [
                f"2026-01-01T00:00:{i*0.1:04.1f}Z,{50.0 + 0.05 * math.sin(2.0 * math.pi * 0.5 * i * 0.1):.4f}"
                for i in range(100)
            ]
            p.write_text("\n".join(lines), encoding="utf-8")
            tr = load_fingrid_csv(str(p))
            self.assertEqual(tr.sample_rate_hz, 10.0)
            rep = run_validation_pipeline(tr, provenance="measured", dataset_name="fingrid_sample")
            self.assertTrue(rep["real_world_measured"])
            self.assertTrue(rep["observability"]["inter_area_0_1_2hz_observable"])
            self.assertFalse(rep["observability"]["sub_synchronous_10_20hz_observable"])

    def test_u6_self_optimizing_scheduler_adapts_to_budget_and_jitter(self) -> None:
        cl = simulate_multi_job_cluster(job_count=8, duration_s=8.0, sample_rate_hz=20.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]

        # Tight 25 ms budget -> selects spectral_phasor
        fast_sched = SelfOptimizingScheduler(time_budget_ms=25.0, jitter_samples=0)
        r_fast = fast_sched.optimize(jobs, cl["sample_rate_hz"])
        self.assertEqual(r_fast["meta_optimizer"]["selected_strategy"], "spectral_phasor")
        self.assertTrue(r_fast["meta_optimizer"]["valid"])

        # Jitter > 0 -> selects robust_minimax
        rob_sched = SelfOptimizingScheduler(time_budget_ms=150.0, jitter_samples=2)
        r_rob = rob_sched.optimize(jobs, cl["sample_rate_hz"])
        self.assertEqual(r_rob["meta_optimizer"]["selected_strategy"], "robust_minimax")
        self.assertTrue(r_rob["meta_optimizer"]["valid"])

    def test_u7_multi_campus_carbon_pricing_sensitivity(self) -> None:
        # Equal electricity price ($60/MWh) so migration happens ONLY when carbon pricing is active
        c1 = CampusNode("coal-grid", "REG1", 60.0, 500.0, 0.0, 100.0, 100.0, 10.0, 2048, 1000.0, 100.0, 0.01, 0.0)
        c2 = CampusNode("hydro-grid", "REG2", 60.0, 50.0, 80.0, 100.0, 100.0, 20.0, 2048, 1200.0, 100.0, 0.01, 30.0)
        job = CampusWorkload("j1", "coal-grid", 20.0, 20.0, 1024, 2.0, 25.0, 100.0, "batch_async")

        r0 = optimize_multi_campus_placement([c1, c2], [job], carbon_price_usd_per_tonne=0.0)
        r_co2 = optimize_multi_campus_placement([c1, c2], [job], carbon_price_usd_per_tonne=50.0)
        self.assertEqual(r0["migrated_count"], 0)
        self.assertEqual(r_co2["migrated_count"], 1)

    def test_u8_independent_scientific_audit_passes_zero_issues(self) -> None:
        audit = run_scientific_audit(REPO_ROOT)
        self.assertTrue(audit["audit_passed"], f"Scientific audit issues: {audit['issues']}")
        self.assertEqual(audit["issue_count"], 0)
        self.assertTrue(audit["readme_mathjax_clean"])


if __name__ == "__main__":
    unittest.main()
