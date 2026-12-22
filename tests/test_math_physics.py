"""Mathematical invariants and physics verification tests for watt-osc v2.0.0."""

from __future__ import annotations

import math
import unittest

from watt_osc.bess import size_bess
from watt_osc.grid_physics import analyze_grid_impact, analyze_three_phase
from watt_osc.models import PROFILES, JobWaveform, TraceData
from watt_osc.simulator import simulate_trace
from watt_osc.spectral import analyze_spectral, compute_welch_psd, hann_window
from watt_osc.stagger import optimize_phase_stagger

try:
    import numpy as np
    from scipy import signal as sp_signal

    HAS_SCIPY = True
except Exception:
    HAS_SCIPY = False


class TestMathAndPhysicsInvariants(unittest.TestCase):
    def test_parseval_ac_rms_matches_time_domain_std(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        p = trace.power_mw
        mean_p = sum(p) / len(p)
        true_std = math.sqrt(sum((x - mean_p) ** 2 for x in p) / len(p))

        s_sum, _ = analyze_spectral(trace, PROFILES["balanced"])

        self.assertAlmostEqual(float(s_sum["ac_rms_mw"]), true_std, places=4)
        welch_rms = float(s_sum["welch_parseval_rms_mw"])
        self.assertLess(abs(welch_rms - true_std) / true_std, 0.02)

    @unittest.skipUnless(HAS_SCIPY, "SciPy/NumPy not installed in this environment")
    def test_welch_psd_matches_scipy_to_machine_precision(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        freqs, psd = compute_welch_psd(trace.power_mw, trace.sample_rate_hz, segment_len=256)

        sp_freqs, sp_psd = sp_signal.welch(
            np.array(trace.power_mw, dtype=float),
            fs=trace.sample_rate_hz,
            window="hann",
            nperseg=256,
            noverlap=128,
            detrend="constant",
            scaling="density",
        )
        self.assertEqual(len(freqs), len(sp_freqs))
        max_abs_diff = float(np.max(np.abs(np.array(psd) - sp_psd)))
        rel_diff = max_abs_diff / float(np.max(sp_psd))
        self.assertLess(rel_diff, 1e-12)

    def test_periodic_hann_window_symmetry_properties(self) -> None:
        w_per = hann_window(8, periodic=True)
        w_sym = hann_window(8, periodic=False)
        self.assertAlmostEqual(w_per[0], 0.0, places=12)
        self.assertAlmostEqual(w_per[4], 1.0, places=12)
        self.assertAlmostEqual(w_sym[0], 0.0, places=12)
        self.assertAlmostEqual(w_sym[-1], 0.0, places=12)

    def test_periodic_phase_stagger_conserves_exact_energy(self) -> None:
        fs = 25.0
        n = 250
        jobs = []
        for idx in range(4):
            wave = [20.0 + 10.0 * math.sin(2.0 * math.pi * 0.5 * i / fs) for i in range(n)]
            jobs.append(JobWaveform(job_id=f"job-{idx}", power_mw=wave, max_shift_s=2.0))

        for method in ("coordinate_descent", "simulated_annealing", "differential_evolution"):
            res = optimize_phase_stagger(jobs, sample_rate_hz=fs, search_steps=20, method=method, periodic=True)
            self.assertAlmostEqual(res["energy_overhead_pct"], 0.0, places=9)
            self.assertAlmostEqual(
                res["baseline"]["mean_mw"],
                res["optimized"]["mean_mw"],
                places=9,
            )

    def test_bess_enforces_physical_c_rate_ceilings(self) -> None:
        trace = simulate_trace(scenario="dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        bess = size_bess(trace, target_ramp_mw_per_s=5.0)
        self.assertLessEqual(bess["effective_c_rate"], bess["max_allowed_c_rate"] + 1e-6)
        self.assertLessEqual(bess["effective_c_rate"], 120.0)
        self.assertGreater(bess["nameplate_energy_mwh"], 0.0)

    def test_bess_steady_state_anchor_removes_start_sample_bias(self) -> None:
        fs = 50.0
        n = 1000
        ts = [i / fs for i in range(n)]
        sin_wave = [100.0 + 15.0 * math.sin(2.0 * math.pi * 0.5 * t) for t in ts]
        cos_wave = [100.0 + 15.0 * math.cos(2.0 * math.pi * 0.5 * t) for t in ts]

        b_sin = size_bess(TraceData(timestamps_s=ts, power_mw=sin_wave, sample_rate_hz=fs, source="sin"), target_ramp_mw_per_s=5.0)
        b_cos = size_bess(TraceData(timestamps_s=ts, power_mw=cos_wave, sample_rate_hz=fs, source="cos"), target_ramp_mw_per_s=5.0)
        ratio = b_cos["nameplate_energy_mwh"] / max(b_sin["nameplate_energy_mwh"], 1e-9)
        self.assertGreater(ratio, 0.90)
        self.assertLess(ratio, 1.10)

    def test_grid_impact_voltage_sag_monotonic_with_short_circuit_mva(self) -> None:
        trace = simulate_trace(scenario="checkpoint", duration_s=20.0, sample_rate_hz=20.0, base_mw=100.0)
        weak_grid = analyze_grid_impact(trace, short_circuit_mva=500.0, x_over_r=5.0)
        strong_grid = analyze_grid_impact(trace, short_circuit_mva=2500.0, x_over_r=5.0)
        self.assertGreater(
            weak_grid["grid_strength"]["estimated_dv_pct"],
            strong_grid["grid_strength"]["estimated_dv_pct"],
        )

    def test_three_phase_never_fabricates_missing_channels(self) -> None:
        res = analyze_three_phase(p_mw=[100.0, 102.0, 99.0])
        self.assertFalse(res["voltage_unbalance_available"])
        self.assertFalse(res["reactive_power_available"])
        self.assertFalse(res["frequency_available"])

        full = analyze_three_phase(
            v_abc_kv=[(230.0, 229.0, 231.0), (228.0, 230.0, 232.0)],
            p_mw=[100.0, 105.0],
            q_mvar=[20.0, 25.0],
            freq_hz=[60.0, 59.95],
        )
        self.assertTrue(full["voltage_unbalance_available"])
        self.assertTrue(full["reactive_power_available"])
        self.assertTrue(full["frequency_available"])
        self.assertGreater(full["max_voltage_unbalance_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
