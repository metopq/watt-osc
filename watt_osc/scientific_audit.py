"""Upgrade 8 — Executable Independent Scientific Audit Engine."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from .adversarial import run_adversarial_suite


def run_scientific_audit(repo_root: str | Path) -> Dict[str, object]:
    """Programmatically verify claim DB references, README math hygiene, and adversarial probes."""
    root = Path(repo_root).resolve()
    db_path = root / "RESEARCH" / "CLAIM_VERIFICATION_DB.json"
    readme_path = root / "README.md"

    issues: List[str] = []
    claim_counts: Dict[str, int] = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0, "F": 0}

    if not db_path.exists():
        issues.append("Missing RESEARCH/CLAIM_VERIFICATION_DB.json")
    else:
        db = json.loads(db_path.read_text(encoding="utf-8"))
        for c in db.get("claims", []):
            cls = c.get("classification", "F")
            if cls in claim_counts:
                claim_counts[cls] += 1
            for key in ("source_code_ref", "test_ref"):
                ref = c.get(key, "")
                if not ref or not (root / ref).exists():
                    issues.append(f"Broken {key} in {c.get('claim_id')}: {ref}")

    readme_ok = False
    if readme_path.exists():
        rtxt = readme_path.read_text(encoding="utf-8")
        forbidden_macros = ("\\operatorname", "\\newcommand", "\\renewcommand")
        found = [m for m in forbidden_macros if m in rtxt]
        if found:
            issues.append(f"Disallowed GitHub MathJax macros in README.md: {found}")
        else:
            readme_ok = True
    else:
        issues.append("Missing README.md")

    adv = run_adversarial_suite()
    if not adv["all_passed"]:
        issues.append(f"Adversarial suite failed {adv['failed_checks']}/{adv['total_checks']} checks")

    return {
        "audit_passed": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
        "claim_classification_counts": claim_counts,
        "readme_mathjax_clean": readme_ok,
        "adversarial_summary": {
            "passed": adv["passed_checks"],
            "total": adv["total_checks"],
            "all_passed": adv["all_passed"],
        },
    }
