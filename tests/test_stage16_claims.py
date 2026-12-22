"""Stage 16 tests: Programmatic verification of CLAIM_VERIFICATION_DB.json references and integrity."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = REPO_ROOT / "RESEARCH" / "CLAIM_VERIFICATION_DB.json"


class TestStage16ClaimVerification(unittest.TestCase):
    def test_claim_db_schema_and_all_code_test_refs_exist(self) -> None:
        self.assertTrue(DB_PATH.exists())
        db = json.loads(DB_PATH.read_text(encoding="utf-8"))
        valid_classes = {"A", "B", "C", "D", "E", "F"}
        self.assertGreaterEqual(len(db["claims"]), 10)
        for c in db["claims"]:
            self.assertIn(c["classification"], valid_classes)
            self.assertTrue((REPO_ROOT / c["source_code_ref"]).exists(), f"Missing {c['source_code_ref']}")
            self.assertTrue((REPO_ROOT / c["test_ref"]).exists(), f"Missing {c['test_ref']}")
            self.assertTrue(len(c["known_limitations"]) > 10)


if __name__ == "__main__":
    unittest.main()
