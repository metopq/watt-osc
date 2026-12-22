"""Ingestion adapters, data validation, security boundaries, and fuzzing tests."""

from __future__ import annotations

import json
import random
import tempfile
import unittest
from pathlib import Path

from watt_osc.bess import size_bess
from watt_osc.forecasting import forecast_power
from watt_osc.ingestion import (
    load_comtrade_ascii,
    load_dcgm_csv,
    load_prometheus_json,
    validate_trace,
)
from watt_osc.io_utils import save_trace_csv
from watt_osc.mcp_server import TOOLS, _handle_tool_call, _resolve_safe_path
from watt_osc.models import PROFILES, TraceData
from watt_osc.scheduler_patch import emit_scheduler_patch
from watt_osc.simulator import simulate_trace
from watt_osc.spectral import analyze_spectral
from watt_osc.time_domain import analyze_time_domain


class TestIngestionAndSecurity(unittest.TestCase):
    def test_validate_trace_catches_nan_inf_negative_and_non_monotonic(self) -> None:
        bad = TraceData(
            timestamps_s=[0.0, 0.1, 0.1, 0.05, 1.5],
            power_mw=[100.0, float("nan"), -5.0, float("inf"), 100.0],
            sample_rate_hz=10.0,
            source="bad_trace",
        )
        rep = validate_trace(bad, strict=False)
        self.assertFalse(rep["valid"])
        self.assertGreater(rep["nan_or_inf_count"], 0)
        self.assertGreater(rep["negative_power_count"], 0)
        self.assertGreater(rep["non_monotonic_timestamps"], 0)

        with self.assertRaises(ValueError):
            validate_trace(bad, strict=True)

    def test_prometheus_dcgm_and_comtrade_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            prom_path = root / "prom.json"
            prom_path.write_text(
                json.dumps(
                    {
                        "status": "success",
                        "data": {
                            "resultType": "matrix",
                            "result": [
                                {
                                    "metric": {"__name__": "cluster_power_mw"},
                                    "values": [[1000.0, "95.5"], [1000.5, "101.0"], [1001.0, "98.0"]],
                                }
                            ],
                        },
                    }
                ),
                encoding="utf-8",
            )
            tr_p = load_prometheus_json(prom_path)
            self.assertEqual(len(tr_p.power_mw), 3)
            self.assertAlmostEqual(tr_p.sample_rate_hz, 2.0, places=3)

            dcgm_path = root / "dcgm.csv"
            dcgm_path.write_text(
                "timestamp,gpu,DCGM_FI_DEV_POWER_USAGE\n"
                "0.0,0,700.0\n0.0,1,700.0\n"
                "0.1,0,650.0\n0.1,1,650.0\n"
                "0.2,0,720.0\n0.2,1,720.0\n",
                encoding="utf-8",
            )
            tr_d = load_dcgm_csv(dcgm_path)
            self.assertEqual(len(tr_d.power_mw), 3)
            self.assertAlmostEqual(tr_d.power_mw[0], 0.0014, places=6)

            cfg_path = root / "rec.cfg"
            dat_path = root / "rec.dat"
            cfg_path.write_text(
                "STATION,REC01,1999\n"
                "1,1A,0D\n"
                "1,P_TOTAL,A,SUB,MW,1.0,0.0,0,-32768,32767,1,1,P\n"
                "60\n"
                "1\n"
                "50.0,3\n"
                "01/01/2026,00:00:00.000000\n"
                "01/01/2026,00:00:00.000000\n"
                "ASCII\n"
                "1.0\n",
                encoding="utf-8",
            )
            dat_path.write_text("1,0,100.0\n2,20000,105.5\n3,40000,98.2\n", encoding="utf-8")
            tr_c = load_comtrade_ascii(cfg_path, dat_path, channel_idx=0)
            self.assertEqual(len(tr_c.power_mw), 3)
            self.assertAlmostEqual(tr_c.power_mw[1], 105.5, places=3)

    def test_scheduler_patch_rejects_injection_characters(self) -> None:
        malicious = [
            {"job_id": "job1; rm -rf / $(whoami) `id`", "shift_s": 1.25},
        ]
        for fmt in ("env", "slurm", "k8s"):
            with self.assertRaises(ValueError):
                emit_scheduler_patch(malicious, fmt=fmt)

    def test_mcp_server_sandbox_blocks_path_traversal_and_enforces_safety(self) -> None:
        self.assertEqual(len(TOOLS), 12)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(PermissionError):
                _resolve_safe_path("/etc/passwd", allowed_root=root)

            trace_file = root / "dom.csv"
            save_trace_csv(simulate_trace("dominion", duration_s=6.0, sample_rate_hz=50.0), trace_file)
            payload = _handle_tool_call(
                "watt_osc_analyze",
                {"trace_path": str(trace_file), "profile": "balanced"},
                allowed_root=root,
            )
            self.assertFalse(payload["_safety_boundary"]["direct_grid_control"])
            self.assertTrue(payload["_safety_boundary"]["human_approval_required"])

    def test_deterministic_fuzzing_never_crashes(self) -> None:
        rng = random.Random(2026)
        profile = PROFILES["balanced"]
        for n in (4, 16, 65):
            const_tr = TraceData(
                timestamps_s=[i * 0.05 for i in range(n)],
                power_mw=[100.0] * n,
                sample_rate_hz=20.0,
                source=f"const_{n}",
            )
            analyze_time_domain(const_tr, profile)
            analyze_spectral(const_tr, profile)
            size_bess(const_tr)

            rand_tr = TraceData(
                timestamps_s=[i * 0.05 for i in range(n)],
                power_mw=[max(0.0, 80.0 + rng.gauss(0.0, 15.0)) for _ in range(n)],
                sample_rate_hz=20.0,
                source=f"rand_{n}",
            )
            analyze_time_domain(rand_tr, profile)
            analyze_spectral(rand_tr, profile)
            size_bess(rand_tr)
            if n >= 20:
                forecast_power(rand_tr, horizon_steps=3, ar_order=3)


if __name__ == "__main__":
    unittest.main()
