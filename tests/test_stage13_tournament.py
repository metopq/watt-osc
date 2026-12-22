"""Stage 13 tests: 6-algorithm tournament and strict hard-constraint rejection."""

from __future__ import annotations

import unittest

from watt_osc.models import JobWaveform
from watt_osc.simulator import simulate_multi_job_cluster
from watt_osc.tournament import run_algorithm_tournament


class TestStage13Tournament(unittest.TestCase):
    def test_tournament_ranks_six_valid_algorithms(self) -> None:
        cl = simulate_multi_job_cluster(job_count=6, duration_s=8.0, sample_rate_hz=20.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
        deps = {jobs[2].job_id: jobs[1].job_id}

        res = run_algorithm_tournament(jobs, cl["sample_rate_hz"], dependencies=deps, search_steps=16, seeds=(0, 1))
        self.assertEqual(len(res["rankings"]), 6)
        self.assertIsNotNone(res["winner"])
        self.assertEqual(res["valid_algorithm_count"], 6)
        self.assertEqual(res["rejected_algorithm_count"], 0)

    def test_tournament_rejects_all_when_peak_cap_impossible(self) -> None:
        cl = simulate_multi_job_cluster(job_count=4, duration_s=6.0, sample_rate_hz=20.0)
        jobs = [JobWaveform(j["job_id"], j["power_mw"], j["max_shift_s"]) for j in cl["jobs"]]
        # Impossible peak cap of 10 MW on a ~100 MW cluster
        res = run_algorithm_tournament(jobs, cl["sample_rate_hz"], peak_cap_mw=10.0, search_steps=10, seeds=(0,))
        self.assertIsNone(res["winner"])
        self.assertEqual(res["valid_algorithm_count"], 0)
        self.assertEqual(res["rejected_algorithm_count"], 6)


if __name__ == "__main__":
    unittest.main()
