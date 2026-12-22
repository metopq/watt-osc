"""SARIF 2.1.0 exporter for GitHub Code Scanning and CI policy gates."""

from __future__ import annotations

from typing import Dict, List

from . import __version__
from .models import Finding


def _sarif_level(severity: str) -> str:
    if severity == "error":
        return "error"
    if severity == "warning":
        return "warning"
    return "note"


def to_sarif(findings: List[Finding], artifact_uri: str) -> Dict[str, object]:
    """Build a valid SARIF 2.1.0 JSON dictionary from watt-osc findings."""
    rules_map: Dict[str, Dict[str, object]] = {}
    results: List[Dict[str, object]] = []

    for f in findings:
        if f.rule_id not in rules_map:
            rules_map[f.rule_id] = {
                "id": f.rule_id,
                "name": f.rule_id,
                "shortDescription": {"text": f.title},
                "fullDescription": {"text": f.message},
                "help": {"text": f.remediation},
                "defaultConfiguration": {"level": _sarif_level(f.severity)},
                "properties": {"domain": f.domain, "tags": ["power", "grid", "ai-datacenter"]},
            }

        results.append(
            {
                "ruleId": f.rule_id,
                "level": _sarif_level(f.severity),
                "message": {"text": f"{f.message} Remediation: {f.remediation}"},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": artifact_uri},
                            "region": {"startLine": 1},
                        }
                    }
                ],
                "properties": f.to_dict(),
            }
        )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "watt-osc",
                        "version": __version__,
                        "informationUri": "https://github.com/metopq/watt-osc",
                        "rules": list(rules_map.values()),
                    }
                },
                "results": results,
            }
        ],
    }
