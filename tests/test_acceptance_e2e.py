"""Product Acceptance & Full End-to-End Workflow Tests (Steps A-J, v2.3.0 in-place)."""

from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

from watt_osc import __version__
from watt_osc.bess import size_bess
from watt_osc.cli import main as cli_main
from watt_osc.ingestion import clean_trace, validate_trace
from watt_osc.io_utils import load_jobs, save_trace_csv
from watt_osc.mcp_server import TOOLS, _handle_tool_call
from watt_osc.models import JobWaveform, TraceData
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.workload import analyze_jobs_synchronization


class TestAcceptanceAndEndToEnd(unittest.TestCase):
    def test_version_preserved_at_2_3_0(self) -> None:
        self.assertEqual(__version__, "2.3.0")

    def test_stagger_objective_is_dimensionless_and_scale_invariant(self) -> None:
        sr = 25.0
        n = 100
        base = [1.0 + 0.5 * math.sin(2.0 * math.pi * 1.0 * (i / sr)) for i in range(n)]
        jobs_1x = [JobWaveform(job_id=f"j{k}", power_mw=list(base), max_shift_s=1.0) for k in range(4)]
        jobs_100x = [JobWaveform(job_id=f"j{k}", power_mw=[x * 100.0 for x in base], max_shift_s=1.0) for k in range(4)]
        r1 = optimize_phase_stagger(jobs_1x, sr, method="coordinate_descent", periodic=True)
        r100 = optimize_phase_stagger(jobs_100x, sr, method="coordinate_descent", periodic=True)
        self.assertEqual(
            [s["shift_samples"] for s in r1["schedule"]],
            [s["shift_samples"] for s in r100["schedule"]],
        )
        self.assertAlmostEqual(
            r1["reduction_pct"]["ac_rms_mw"], r100["reduction_pct"]["ac_rms_mw"], places=2
        )

    def test_bess_rejects_zero_duration_and_non_monotonic_timestamps(self) -> None:
        same_ts = TraceData([1.0, 1.0, 1.0], [100.0, 150.0, 100.0], "same", 50.0)
        with self.assertRaises(ValueError):
            size_bess(same_ts, target_ramp_mw_per_s=5.0)

        non_mono = TraceData([0.0, 0.04, 0.02, 0.06], [100.0, 120.0, 110.0, 130.0], "nm", 50.0)
        with self.assertRaises(ValueError):
            size_bess(non_mono, target_ramp_mw_per_s=5.0)

        ok_tr = TraceData([0.0, 0.02, 0.04, 0.06], [100.0, 130.0, 100.0, 130.0], "ok", 50.0)
        res = size_bess(ok_tr, target_ramp_mw_per_s=5.0)
        self.assertEqual(res["assumptions"]["design_status"], "indicative_screening_only")
        self.assertEqual(res["assumptions"]["ambient_temp_c"], 25.0)

    def test_clean_trace_repairs_nan_duplicates_and_order(self) -> None:
        dirty = TraceData(
            timestamps_s=[0.04, 0.0, 0.02, 0.02, 0.06, 0.08],
            power_mw=[102.0, 100.0, 105.0, 115.0, float("nan"), 104.0],
            source="dirty_meter",
            sample_rate_hz=50.0,
        )
        before = validate_trace(dirty)
        self.assertFalse(before["valid"])

        cleaned, summary = clean_trace(dirty)
        self.assertEqual(summary["dropped_non_finite"], 1)
        self.assertEqual(summary["merged_duplicates"], 1)
        after = validate_trace(cleaned)
        self.assertTrue(after["valid"])
        self.assertEqual(cleaned.power_mw[1], 110.0)  # mean of 105 & 115

    def test_full_e2e_workflow_a_through_j(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        jobs_path = repo_root / "examples" / "synced_4job_cluster.json"
        dom_path = repo_root / "examples" / "dominion_class_14_7hz.csv"

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            # A-C: Load, validate, analyze Dominion trace -> SARIF & JSON
            self.assertEqual(cli_main(["validate", str(dom_path), "--format", "json"]), 0)
            sarif_out = tmp / "out.sarif"
            self.assertEqual(
                cli_main(["analyze", str(dom_path), "--format", "sarif", "--output", str(sarif_out), "--fail-on", "none"]),
                0,
            )
            sarif_doc = json.loads(sarif_out.read_text(encoding="utf-8"))
            self.assertEqual(sarif_doc["version"], "2.1.0")

            # D: Workload synchronization risk via CLI & MCP
            sync_out = tmp / "sync.json"
            self.assertEqual(cli_main(["sync-risk", str(jobs_path), "--format", "json", "--output", str(sync_out)]), 0)
            sync_data = json.loads(sync_out.read_text(encoding="utf-8"))
            self.assertGreater(sync_data["mean_pairwise_correlation"], 0.8)
            self.assertEqual(sync_data["risk_level"], "critical")

            # E: Phase desynchronization + SLURM/K8s patch emission
            stag_out = tmp / "stagger.json"
            self.assertEqual(
                cli_main(["stagger", str(jobs_path), "--method", "auto", "--format", "json", "--output", str(stag_out)]),
                0,
            )
            stag_data = json.loads(stag_out.read_text(encoding="utf-8"))
            self.assertGreater(stag_data["reduction_pct"]["ac_rms_mw"], 70.0)

            k8s_out = tmp / "patch.yaml"
            self.assertEqual(cli_main(["emit-patch", str(jobs_path), "--format", "k8s", "--output", str(k8s_out)]), 0)
            self.assertIn("kind: Job", k8s_out.read_text(encoding="utf-8"))

            # F-G: Size residual BESS on the optimized residual waveform
            opt_wave = stag_data["optimized_waveform_mw"]
            sr = float(stag_data["sample_rate_hz"])
            res_trace = TraceData(
                timestamps_s=[i / sr for i in range(len(opt_wave))],
                power_mw=opt_wave,
                source="staggered_residual",
                sample_rate_hz=sr,
            )
            res_csv = tmp / "residual.csv"
            save_trace_csv(res_trace, res_csv)
            bess_out = tmp / "bess.json"
            self.assertEqual(cli_main(["bess-size", str(res_csv), "--format", "json", "--output", str(bess_out)]), 0)
            bess_data = json.loads(bess_out.read_text(encoding="utf-8"))
            self.assertLessEqual(bess_data["effective_c_rate"], bess_data["max_allowed_c_rate"])

            # H-J: Compliance, NERC, Audit, and all 12 MCP tools
            self.assertEqual(cli_main(["compliance", str(dom_path), "--format", "json", "--output", str(tmp / "comp.json")]), 0)
            self.assertEqual(cli_main(["nerc-report", str(dom_path), "--format", "json", "--output", str(tmp / "nerc.json")]), 0)
            self.assertEqual(cli_main(["audit", "--repo-root", str(repo_root), "--format", "json"]), 0)

            self.assertEqual(len(TOOLS), 12)
            mcp_sync = _handle_tool_call("watt_osc_sync_risk", {"jobs_path": "examples/synced_4job_cluster.json"}, allowed_root=repo_root)
            self.assertEqual(mcp_sync["risk_level"], "critical")
            self.assertFalse(mcp_sync["_safety_boundary"]["direct_grid_control"])


if __name__ == "__main__":
    unittest.main()
