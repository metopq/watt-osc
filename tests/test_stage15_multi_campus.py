"""Stage 15 tests: Multi-campus migration feasibility, cost/carbon savings, and rejection bounds."""

from __future__ import annotations

import unittest

from watt_osc.multi_campus import CampusNode, CampusWorkload, optimize_multi_campus_placement


class TestStage15MultiCampus(unittest.TestCase):
    def test_migrates_flexible_batch_job_and_keeps_heavy_tight_job_local(self) -> None:
        campuses = [
            CampusNode(
                campus_id="pjm-nova",
                grid_region="PJM",
                electricity_usd_per_mwh=95.0,
                carbon_g_per_kwh=380.0,
                renewable_surplus_mw=0.0,
                available_headroom_mw=120.0,
                transmission_limit_mw=150.0,
                bess_available_mwh=20.0,
                available_gpus=4096,
                short_circuit_mva=1200.0,
                wan_bw_gbps=100.0,
                wan_egress_usd_per_gb=0.01,
                rtt_ms_from_origin=0.0,
            ),
            CampusNode(
                campus_id="ercot-west",
                grid_region="ERCOT",
                electricity_usd_per_mwh=28.0,
                carbon_g_per_kwh=120.0,
                renewable_surplus_mw=80.0,
                available_headroom_mw=100.0,
                transmission_limit_mw=120.0,
                bess_available_mwh=40.0,
                available_gpus=4096,
                short_circuit_mva=1500.0,
                wan_bw_gbps=100.0,
                wan_egress_usd_per_gb=0.01,
                rtt_ms_from_origin=42.0,
            ),
        ]
        workloads = [
            # Flexible, checkpoint-light batch training -> SHOULD migrate to ercot-west
            CampusWorkload(
                job_id="batch-pretrain-1",
                origin_campus_id="pjm-nova",
                power_mw=40.0,
                duration_h=24.0,
                gpus_required=2048,
                dataset_tb=5.0,
                deadline_h=30.0,
                max_rtt_ms=100.0,
                coupling_type="batch_async",
            ),
            # Massive 500 TB dataset + tight 12h deadline + low RTT -> MUST stay local
            CampusWorkload(
                job_id="sync-heavy-2",
                origin_campus_id="pjm-nova",
                power_mw=30.0,
                duration_h=10.0,
                gpus_required=1024,
                dataset_tb=500.0,
                deadline_h=12.0,
                max_rtt_ms=10.0,
                coupling_type="tightly_coupled_sync",
            ),
        ]

        res = optimize_multi_campus_placement(campuses, workloads)
        self.assertEqual(res["migrated_count"], 1)
        self.assertEqual(res["kept_local_count"], 1)
        self.assertGreater(res["total_net_savings_usd"], 50000.0)
        self.assertGreater(res["total_co2_saved_tonnes"], 200.0)

        by_id = {d["job_id"]: d for d in res["decisions"]}
        self.assertEqual(by_id["batch-pretrain-1"]["assigned_campus"], "ercot-west")
        self.assertEqual(by_id["sync-heavy-2"]["assigned_campus"], "pjm-nova")
        self.assertIn("ercot-west", by_id["sync-heavy-2"]["rejected_alternatives"])


if __name__ == "__main__":
    unittest.main()
