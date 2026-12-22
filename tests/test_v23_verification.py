"""Phase 6 & Phase 8 — v2.3.0 Verification, Regression, Scalability & Constraint Tests."""

from __future__ import annotations

import json
import math
import time
import unittest
from pathlib import Path

from watt_osc import __version__
from watt_osc.bess import size_bess
from watt_osc.cli import main as cli_main
from watt_osc.discovery import compute_harmonic_cancellation_bound
from watt_osc.ingestion import validate_trace
from watt_osc.mcp_server import TOOLS, _handle_tool_call
from watt_osc.models import JobWaveform, TraceData
from watt_osc.scheduler_patch import emit_scheduler_patch
from watt_osc.simulator import simulate_trace
from watt_osc.spectral import compute_amplitude_spectrum, compute_welch_psd
from watt_osc.stagger import optimize_phase_stagger


class TestV23Verification(unittest.TestCase):
    def test_bess_custom_overrides_applied(self) -> None:
        trace = simulate_trace("dominion", duration_s=8.0, sample_rate_hz=50.0, seed=7)
        base = size_bess(trace, target_ramp_mw_per_s=5.0)
        custom = size_bess(
            trace,
            target_ramp_mw_per_s=5.0,
            capex_usd_per_kwh=500.0,
            capex_usd_per_kw=300.0,
            usable_soc_window=0.50,
            round_trip_efficiency=0.80,
        )
        self.assertEqual(base["overrides_applied"], {})
        self.assertIn("capex_usd_per_kwh", custom["overrides_applied"])
        self.assertGreater(
            custom["all_technologies"]["lfp"]["indicative_capex_usd"],
            base["all_technologies"]["lfp"]["indicative_capex_usd"],
        )

    def test_stagger_causal_non_periodic_energy_accounting(self) -> None:
        sr = 20.0
        n = 80
        wave = [10.0 + 6.0 * math.sin(2.0 * math.pi * 1.0 * (i / sr)) for i in range(n)]
        jobs = [
            JobWaveform(job_id=f"j{k}", power_mw=list(wave), max_shift_s=1.0, idle_power_mw=4.0)
            for k in range(4)
        ]
        per = optimize_phase_stagger(jobs, sr, method="coordinate_descent", periodic=True)
        self.assertTrue(per["energy_accounting"]["exact_energy_conserved"])
        self.assertEqual(per["energy_overhead_pct"], 0.0)

        lin = optimize_phase_stagger(jobs, sr, method="coordinate_descent", periodic=False)
        acct = lin["energy_accounting"]
        self.assertEqual(acct["accounting_basis"], "causal_linear_horizon")
        if any(s["shift_samples"] > 0 for s in lin["schedule"]):
            self.assertGreater(acct["idle_padding_energy_mwh"], 0.0)
            self.assertGreater(acct["tail_deferred_energy_mwh"], 0.0)
            self.assertFalse(acct["exact_energy_conserved"])

    def test_stagger_gpu_budget_and_deadline_constraints(self) -> None:
        sr = 10.0
        n = 50  # 5.0 s window
        wave = [8.0 + 4.0 * math.sin(2.0 * math.pi * 1.0 * (i / sr)) for i in range(n)]
        jobs = [
            JobWaveform(job_id="j0", power_mw=list(wave), max_shift_s=2.0, gpu_count=512, deadline_s=5.0),
            JobWaveform(job_id="j1", power_mw=list(wave), max_shift_s=2.0, gpu_count=512, deadline_s=5.5),
        ]
        # Tight deadline (5.0s window, j1 deadline 5.5s => max shift <= 0.5s)
        res = optimize_phase_stagger(jobs, sr, method="coordinate_descent", periodic=False, gpu_budget=1024)
        self.assertTrue(res["constraints_satisfied"])
        self.assertLessEqual(res["schedule"][1]["shift_s"], 0.5 + 1e-6)

        # Infeasible GPU budget (needs 1024, budget 512)
        infeas = optimize_phase_stagger(jobs, sr, method="coordinate_descent", periodic=True, gpu_budget=512)
        self.assertFalse(infeas["constraints_satisfied"])
        self.assertTrue(infeas["hardware_intervention_required"])

    def test_stagger_frequency_selective_and_spectral_phasor(self) -> None:
        sr = 50.0
        n = 200
        wave = [15.0 + 8.0 * math.sin(2.0 * math.pi * 14.7 * (i / sr)) for i in range(n)]
        jobs = [JobWaveform(job_id=f"j{k}", power_mw=list(wave), max_shift_s=1.0) for k in range(4)]
        res = optimize_phase_stagger(jobs, sr, method="spectral_phasor", periodic=True, target_band_hz=(14.0, 15.5))
        self.assertEqual(res["method"], "spectral_phasor")
        self.assertGreater(res["reduction_pct"]["ac_rms_mw"], 50.0)

    def test_scheduler_patch_k8s_dns_1123_and_slurm_begin(self) -> None:
        sched = [
            {"job_id": "Train_Job_Alpha", "rack_group": "Pod_A", "shift_s": 0.0},
            {"job_id": "Train_Job_Beta", "rack_group": "Pod_B", "shift_s": 2.4},
        ]
        k8s = emit_scheduler_patch(sched, fmt="k8s")
        self.assertIn("name: train-job-alpha", k8s)
        self.assertIn("name: train-job-beta", k8s)
        self.assertIn('watt-osc.io/original-job-id: "Train_Job_Beta"', k8s)
        self.assertNotIn("name: Train_Job_Beta", k8s)

        slurm = emit_scheduler_patch(sched, fmt="slurm")
        self.assertIn(f"watt-osc v{__version__}", slurm)
        self.assertIn("--begin=now+3seconds", slurm)

    def test_scalability_1000_jobs_harmonic_bound(self) -> None:
        sr = 20.0
        n = 64
        base_wave = [1.0 + 0.5 * math.sin(2.0 * math.pi * 1.25 * (i / sr)) for i in range(n)]
        jobs = [JobWaveform(job_id=f"job_{k}", power_mw=base_wave, max_shift_s=1.0) for k in range(1000)]
        t0 = time.perf_counter()
        bound = compute_harmonic_cancellation_bound(jobs, sr, max_bins=4)
        elapsed = time.perf_counter() - t0
        self.assertTrue(bound["exact_cancellation_possible"])
        self.assertEqual(bound["irreducible_ac_rms_lower_bound_mw"], 0.0)
        self.assertLess(elapsed, 2.0)

    def test_irregular_timestamps_and_clock_drift(self) -> None:
        ts = [0.0, 0.02, 0.04, 0.15, 0.17, 0.19, 0.21, 0.50, 0.52, 0.54]
        pw = [100.0 + (i % 3) * 5.0 for i in range(len(ts))]
        tr = TraceData(timestamps_s=ts, power_mw=pw, source="drift_test", sample_rate_hz=50.0)
        rep = validate_trace(tr)
        self.assertGreater(rep["gap_count"], 0)
        self.assertGreater(rep["clock_jitter_pct"], 5.0)

    def test_cli_audit_tournament_and_mcp_11_tools(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        rc_aud = cli_main(["audit", "--repo-root", str(repo_root), "--format", "json"])
        self.assertEqual(rc_aud, 0)
        rc_trn = cli_main(["tournament", str(repo_root / "examples" / "synced_4job_cluster.json"), "--format", "json"])
        self.assertEqual(rc_trn, 0)

        self.assertEqual(len(TOOLS), 11)
        aud_mcp = _handle_tool_call("watt_osc_scientific_audit", {}, allowed_root=repo_root)
        self.assertTrue(aud_mcp["audit_passed"])
        trn_mcp = _handle_tool_call(
            "watt_osc_algorithm_tournament",
            {"jobs_path": "examples/synced_4job_cluster.json"},
            allowed_root=repo_root,
        )
        self.assertIn("winner", trn_mcp)

    def test_independent_scipy_numpy_verification_if_available(self) -> None:
        try:
            import numpy as np
            from scipy.signal import welch
        except ImportError:
            self.skipTest("numpy/scipy not installed in zero-dep offline environment")

        sr = 50.0
        n = 512
        sig = [100.0 + 10.0 * math.sin(2.0 * math.pi * 5.0 * (i / sr)) for i in range(n)]
        freqs, psd = compute_welch_psd(sig, sr, segment_len=256)
        ref_f, ref_p = welch(np.array(sig), fs=sr, nperseg=256, window="hann", detrend="constant")
        max_rel = max(abs(a - b) / max(1e-12, abs(b)) for a, b in zip(psd, ref_p))
        self.assertLess(max_rel, 1e-6)


if __name__ == "__main__":
    unittest.main()
