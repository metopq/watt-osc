"""Unit, physics-verification, SARIF, MCP, and CLI tests for watt-osc."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from watt_osc.bess import size_bess
from watt_osc.io_utils import compute_risk_score, load_profile, load_trace, save_trace_csv
from watt_osc.mcp_server import _handle_tool_call
from watt_osc.models import JobWaveform
from watt_osc.nerc import build_nerc_report
from watt_osc.sarif import to_sarif
from watt_osc.simulator import simulate_multi_job_cluster, simulate_trace
from watt_osc.spectral import analyze_spectral, compute_amplitude_spectrum, fft_radix2
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.time_domain import analyze_time_domain


class TestSpectralPhysics(unittest.TestCase):
    def test_fft_recovers_exact_sine_frequency_and_amplitude(self) -> None:
        fs = 64.0
        n = 512
        freq = 14.75
        amp = 6.0
        sig = [100.0 + amp * math.sin(2.0 * math.pi * freq * i / fs) for i in range(n)]
        freqs, amps = compute_amplitude_spectrum(sig, fs)
        peak_idx = max(range(1, len(amps)), key=lambda i: amps[i])
        self.assertAlmostEqual(freqs[peak_idx], freq, delta=0.2)
        self.assertAlmostEqual(amps[peak_idx], amp, delta=0.35)

    def test_fft_rejects_non_power_of_two(self) -> None:
        with self.assertRaises(ValueError):
            fft_radix2([1.0 + 0j, 2.0 + 0j, 3.0 + 0j])

    def test_dominion_scenario_flags_sub_synchronous_band(self) -> None:
        trace = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        profile = load_profile("balanced")
        s_sum, findings = analyze_spectral(trace, profile)
        rule_ids = {f.rule_id for f in findings}
        self.assertIn("WOSC-F03", rule_ids)
        self.assertIn("WOSC-F01", rule_ids)
        self.assertTrue(any(14.5 <= p["frequency_hz"] <= 15.0 for p in s_sum["dominant_peaks"]))

    def test_low_sample_rate_emits_aliasing_warning(self) -> None:
        trace = simulate_trace("healthy", duration_s=40.0, sample_rate_hz=2.0, base_mw=100.0)
        profile = load_profile("balanced")
        _, findings = analyze_spectral(trace, profile)
        self.assertIn("WOSC-S01", {f.rule_id for f in findings})


class TestTimeDomain(unittest.TestCase):
    def test_healthy_trace_passes_all_time_and_spectral_checks(self) -> None:
        trace = simulate_trace("healthy", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        profile = load_profile("balanced")
        _, t_find = analyze_time_domain(trace, profile)
        _, s_find = analyze_spectral(trace, profile)
        self.assertEqual(t_find + s_find, [])
        self.assertEqual(compute_risk_score(t_find + s_find), 0)

    def test_checkpoint_scenario_flags_ramp_and_swing(self) -> None:
        trace = simulate_trace("checkpoint", duration_s=30.0, sample_rate_hz=50.0, base_mw=100.0)
        profile = load_profile("balanced")
        _, findings = analyze_time_domain(trace, profile)
        ids = {f.rule_id for f in findings}
        self.assertIn("WOSC-T01", ids)
        self.assertIn("WOSC-T02", ids)


class TestPhaseStaggerMoat(unittest.TestCase):
    def test_zero_waste_cancellation_reduces_harmonics_with_constant_mean(self) -> None:
        payload = simulate_multi_job_cluster(job_count=4, duration_s=10.0, sample_rate_hz=25.0)
        jobs = [
            JobWaveform(
                job_id=j["job_id"],
                power_mw=j["power_mw"],
                priority=j["priority"],
                max_shift_s=j["max_shift_s"],
                rack_group=j["rack_group"],
            )
            for j in payload["jobs"]
        ]
        res = optimize_phase_stagger(jobs, payload["sample_rate_hz"])
        self.assertEqual(res["energy_overhead_pct"], 0.0)
        self.assertAlmostEqual(
            res["baseline"]["mean_mw"], res["optimized"]["mean_mw"], places=3
        )
        self.assertGreater(res["reduction_pct"]["ac_rms_mw"], 40.0)
        self.assertGreater(res["reduction_pct"]["dynamic_range_mw"], 40.0)


class TestBessAndCompliance(unittest.TestCase):
    def test_bess_sizes_non_zero_for_spiky_trace(self) -> None:
        trace = simulate_trace("allreduce", duration_s=10.0, sample_rate_hz=50.0, base_mw=100.0)
        out = size_bess(trace, target_ramp_mw_per_s=5.0)
        self.assertGreater(out["rated_power_mw"], 0.0)
        self.assertGreater(out["nameplate_energy_mwh"], out["usable_energy_mwh"])
        self.assertGreater(out["indicative_capex_usd"], 0.0)

    def test_nerc_report_flags_in_scope_and_missing_dfr(self) -> None:
        trace = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=10.0, base_mw=100.0)
        profile = load_profile("balanced")
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        report = build_nerc_report(trace, t_sum, s_sum, t_find + s_find, 120.0, 230.0)
        self.assertTrue(report["facility"]["registration_in_scope"])
        self.assertEqual(report["overall_status"], "ACTION_REQUIRED")

    def test_sarif_schema_valid(self) -> None:
        trace = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
        profile = load_profile("balanced")
        _, t_find = analyze_time_domain(trace, profile)
        _, s_find = analyze_spectral(trace, profile)
        sarif = to_sarif(t_find + s_find, "dom.csv")
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "watt-osc")
        self.assertGreater(len(sarif["runs"][0]["results"]), 0)


class TestMcpAndCli(unittest.TestCase):
    def test_mcp_and_cli_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            csv_path = Path(td) / "dom.csv"
            trace = simulate_trace("dominion", duration_s=10.0, sample_rate_hz=50.0, base_mw=100.0)
            save_trace_csv(trace, csv_path)
            loaded = load_trace(csv_path)
            self.assertEqual(len(loaded.power_mw), len(trace.power_mw))

            mcp_res = _handle_tool_call("watt_osc_analyze", {"trace_path": str(csv_path)})
            self.assertGreater(mcp_res["risk_score"], 0)

            proc = subprocess.run(
                [sys.executable, "-m", "watt_osc", "analyze", str(csv_path), "--format", "json", "--fail-on", "none"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout)
            self.assertEqual(data["profile"], "balanced")
            self.assertGreater(data["finding_count"], 0)


if __name__ == "__main__":
    unittest.main()
