"""Unit tests for watt-osc v2.0.0 advanced engines (Engines 1-8)."""

from __future__ import annotations

import math
import unittest

from watt_osc.bess import size_bess
from watt_osc.compliance import build_compliance_report
from watt_osc.forecasting import detect_change_points_cusum, forecast_power
from watt_osc.models import PROFILES, JobWaveform
from watt_osc.simulator import simulate_campus_twin, simulate_multi_job_cluster, simulate_trace
from watt_osc.spectral import analyze_spectral, compute_stft, detect_interharmonics, haar_multiresolution
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.time_domain import analyze_time_domain
from watt_osc.workload import correlate_workload_power, estimate_cluster_synchronization_risk


class TestEnginesV2(unittest.TestCase):
    def test_stft_and_haar_and_interharmonics(self) -> None:
        fs = 50.0
        n = 512
        sig = [
            100.0 + 10.0 * math.sin(2.0 * math.pi * (5.0 if i < n // 2 else 15.0) * i / fs)
            for i in range(n)
        ]
        stft = compute_stft(sig, sample_rate_hz=fs, window_len=128, hop_len=64)
        self.assertGreater(stft["frame_count"], 3)
        self.assertGreater(stft["frequency_drift_hz"], 5.0)

        haar = haar_multiresolution(sig, sample_rate_hz=fs, max_levels=4)
        self.assertEqual(len(haar), 4)
        self.assertTrue(all(lvl["detail_energy_pct"] >= 0.0 for lvl in haar))

        peaks = [
            {"frequency_hz": 5.0, "amplitude_mw": 10.0},
            {"frequency_hz": 10.0, "amplitude_mw": 4.0},
            {"frequency_hz": 7.3, "amplitude_mw": 3.0},
        ]
        inter = detect_interharmonics(peaks)
        self.assertTrue(any(abs(p["frequency_hz"] - 7.3) < 1e-6 for p in inter))

    def test_workload_correlation_and_sync_risk(self) -> None:
        fs = 20.0
        n = 200
        activity = [1.0 if (i % 20) in (0, 1, 2) else 0.0 for i in range(n)]
        power = [100.0 - 25.0 * activity[i - 3] if i >= 3 else 100.0 for i in range(n)]
        corr = correlate_workload_power(power, activity, sample_rate_hz=fs, max_lag_samples=6)
        self.assertEqual(corr["best_lag_samples"], 3)
        self.assertLess(corr["best_lag_pearson_r"], -0.8)

        risk = estimate_cluster_synchronization_risk(
            fleet=[
                {"accelerator": "nvidia_gb200_nvl72", "count": 64},
                {"accelerator": "amd_mi300x", "count": 128},
                {"accelerator": "tpu_v5p", "count": 64},
            ],
            synchronized_fraction=0.85,
        )
        self.assertGreater(risk["total_rated_it_mw"], 0.0)
        self.assertGreater(risk["worst_case_checkpoint_swing_mw"], 0.0)
        self.assertIn(risk["synchronization_risk_level"], ("LOW", "MODERATE", "HIGH", "CRITICAL"))

    def test_stagger_methods_dependencies_and_hardware_fallback(self) -> None:
        cluster = simulate_multi_job_cluster(job_count=4, duration_s=8.0, sample_rate_hz=20.0)
        jobs = [
            JobWaveform(job_id=j["job_id"], power_mw=j["power_mw"], max_shift_s=j["max_shift_s"])
            for j in cluster["jobs"]
        ]
        j0, j1 = jobs[0].job_id, jobs[1].job_id
        res_auto = optimize_phase_stagger(
            jobs,
            sample_rate_hz=cluster["sample_rate_hz"],
            search_steps=16,
            method="auto",
            periodic=True,
            dependencies={j1: j0},
        )
        self.assertIn(res_auto["method"], ("coordinate_descent", "simulated_annealing", "differential_evolution"))
        sched = {row["job_id"]: row["shift_samples"] for row in res_auto["schedule"]}
        self.assertGreaterEqual(sched[j1], sched[j0])

        res_cap = optimize_phase_stagger(
            jobs,
            sample_rate_hz=cluster["sample_rate_hz"],
            search_steps=12,
            method="simulated_annealing",
            periodic=False,
            peak_cap_mw=10.0,
        )
        self.assertTrue(res_cap["hardware_intervention_required"])

    def test_forecasting_models_and_cusum_change_points(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        fc = forecast_power(trace, horizon_steps=10, train_ratio=0.8, ar_order=6)
        self.assertIn("ar_yule_walker", fc["held_out_metrics"])
        self.assertIn("holt_double_exp", fc["held_out_metrics"])
        self.assertIn("kalman_1d", fc["held_out_metrics"])
        self.assertEqual(fc["best_held_out_model"], "ar_yule_walker")
        self.assertLess(fc["held_out_metrics"]["ar_yule_walker"]["rmse_mw"], 1.0)
        self.assertEqual(len(fc["horizon_forecast"]), 10)

        step_sig = [100.0 + (0.1 if i % 2 == 0 else -0.1) for i in range(60)] + [
            130.0 + (0.1 if i % 2 == 0 else -0.1) for i in range(60)
        ]
        cps = detect_change_points_cusum(step_sig, threshold_sigma=4.0, drift_sigma=0.5)
        self.assertTrue(any(58 <= idx <= 68 for idx in cps))

    def test_bess_tco_hybrid_and_sensitivity(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        bess = size_bess(trace, target_ramp_mw_per_s=5.0)
        self.assertGreater(bess["lifecycle_tco_10yr_usd"], bess["indicative_capex_usd"])
        self.assertIn("hybrid_design", bess)
        self.assertGreater(len(bess["sensitivity"]), 2)

    def test_multi_standard_compliance_honesty(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        profile = PROFILES["balanced"]
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        comp = build_compliance_report(trace, t_sum, s_sum, t_find + s_find, capacity_mw=120.0, voltage_kv=230.0)
        self.assertIn("disclaimer", comp)
        rules_by_id = {r["id"]: r for r in comp["rules"]}
        self.assertEqual(rules_by_id["IEEE-519-PROXY"]["result"], "UNVERIFIABLE_NEEDS_VI_WAVEFORMS")
        self.assertIn("NERC-L3-01", rules_by_id)
        self.assertIn("IEEE-2800-RAMP", rules_by_id)
        self.assertIn("IEC-61000-4-30-DQ", rules_by_id)

    def test_simulator_disconnect_noise_and_campus_twin(self) -> None:
        disc = simulate_trace(scenario="disconnect", duration_s=10.0, sample_rate_hz=20.0, base_mw=100.0)
        self.assertLess(min(disc.power_mw), 40.0)

        n1 = simulate_trace(scenario="healthy", duration_s=5.0, sample_rate_hz=20.0, noise_sigma_mw=1.5, seed=99)
        n2 = simulate_trace(scenario="healthy", duration_s=5.0, sample_rate_hz=20.0, noise_sigma_mw=1.5, seed=99)
        self.assertEqual(n1.power_mw, n2.power_mw)

        twin = simulate_campus_twin(campuses=2, mw_per_campus=80.0, renewable_mw=20.0, duration_s=10.0, sample_rate_hz=20.0)
        self.assertEqual(twin["campuses"], 2)
        self.assertEqual(len(twin["net_substation_mw"]), 200)
        self.assertEqual(len(twin["campus_traces_mw"]), 2)


if __name__ == "__main__":
    unittest.main()
