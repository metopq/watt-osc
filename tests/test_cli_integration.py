"""End-to-end CLI integration and repository hygiene tests for watt-osc v2.0.0."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from watt_osc.cli import main as cli_main

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestCliIntegrationAndHygiene(unittest.TestCase):
    def test_all_cli_subcommands_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dom_csv = root / "dom.csv"
            cluster_json = REPO_ROOT / "examples" / "synced_4job_cluster.json"

            self.assertEqual(cli_main(["simulate", "--scenario", "dominion", "--output", str(dom_csv)]), 0)
            self.assertEqual(cli_main(["validate", str(dom_csv), "--format", "json"]), 0)

            sarif_out = root / "dom.sarif"
            rc_err = cli_main(["analyze", str(dom_csv), "--format", "sarif", "--output", str(sarif_out), "--fail-on", "error"])
            self.assertEqual(rc_err, 1)
            self.assertTrue(sarif_out.exists())

            stagger_out = root / "stagger.json"
            self.assertEqual(
                cli_main(["stagger", str(cluster_json), "--method", "simulated_annealing", "--format", "json", "--output", str(stagger_out)]),
                0,
            )
            stagger_data = json.loads(stagger_out.read_text(encoding="utf-8"))
            self.assertEqual(stagger_data["method"], "simulated_annealing")

            self.assertEqual(cli_main(["bess-size", str(dom_csv), "--format", "json", "--output", str(root / "bess.json")]), 0)
            self.assertEqual(cli_main(["nerc-report", str(dom_csv), "--capacity-mw", "120", "--voltage-kv", "230", "--format", "json", "--output", str(root / "nerc.json")]), 0)
            self.assertEqual(cli_main(["compliance", str(dom_csv), "--capacity-mw", "120", "--voltage-kv", "230", "--format", "json", "--output", str(root / "comp.json")]), 0)
            self.assertEqual(cli_main(["forecast", str(dom_csv), "--horizon", "8", "--format", "json", "--output", str(root / "fc.json")]), 0)
            self.assertEqual(cli_main(["grid-impact", str(dom_csv), "--format", "json", "--output", str(root / "grid.json")]), 0)
            self.assertEqual(cli_main(["compare-mitigations", str(cluster_json), "--format", "json", "--output", str(root / "cmp.json")]), 0)
            self.assertEqual(cli_main(["emit-patch", str(cluster_json), "--format", "slurm", "--output", str(root / "patch.sh")]), 0)
            self.assertEqual(cli_main(["twin", "--campuses", "2", "--mw-per-campus", "80", "--output", str(root / "twin.csv")]), 0)

    def test_action_yml_description_within_marketplace_limit(self) -> None:
        action_text = (REPO_ROOT / "action.yml").read_text(encoding="utf-8")
        for line in action_text.splitlines():
            if line.startswith("description:"):
                desc = line.split("description:", 1)[1].strip().strip('"').strip("'")
                self.assertLessEqual(len(desc), 125)
                break
        else:
            self.fail("description field missing from action.yml")


if __name__ == "__main__":
    unittest.main()
