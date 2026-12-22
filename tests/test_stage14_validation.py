"""Stage 14 tests: Real-world validation pipeline, provenance separation, and Nyquist gating."""

from __future__ import annotations

import unittest

from watt_osc.simulator import simulate_trace
from watt_osc.validation_pipeline import PUBLIC_DATASET_CATALOG, run_validation_pipeline


class TestStage14ValidationPipeline(unittest.TestCase):
    def test_rejects_unclassified_provenance(self) -> None:
        tr = simulate_trace("dominion", duration_s=5.0, sample_rate_hz=50.0)
        with self.assertRaises(ValueError):
            run_validation_pipeline(tr, provenance="unverified_claim", dataset_name="bad")

    def test_separates_synthetic_from_measured_and_checks_nyquist(self) -> None:
        tr_50 = simulate_trace("dominion", duration_s=5.0, sample_rate_hz=50.0)
        rep_syn = run_validation_pipeline(tr_50, provenance="synthetic", dataset_name="dominion_sim")
        self.assertFalse(rep_syn["real_world_measured"])
        self.assertTrue(rep_syn["observability"]["sub_synchronous_10_20hz_observable"])
        self.assertIn("MUST NOT be presented as real-world", rep_syn["provenance_notice"])

        # 10 Hz trace (MIT Supercloud / Fingrid cadence) observes inter-area 0.1-2 Hz but NOT 10-20 Hz
        tr_10 = simulate_trace("healthy", duration_s=10.0, sample_rate_hz=10.0)
        rep_10 = run_validation_pipeline(tr_10, provenance="measured", dataset_name="fingrid_10hz_sample")
        self.assertTrue(rep_10["real_world_measured"])
        self.assertTrue(rep_10["observability"]["inter_area_0_1_2hz_observable"])
        self.assertFalse(rep_10["observability"]["sub_synchronous_10_20hz_observable"])

    def test_public_dataset_catalog_has_licenses_and_gaps(self) -> None:
        self.assertGreaterEqual(len(PUBLIC_DATASET_CATALOG), 6)
        for ds in PUBLIC_DATASET_CATALOG:
            self.assertIn("license", ds)
            self.assertIn("validation_gap", ds)
            self.assertEqual(ds["provenance"], "measured")


if __name__ == "__main__":
    unittest.main()
