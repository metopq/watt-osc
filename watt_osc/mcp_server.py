"""Engine 10 — Hardened, Sandboxed JSON-RPC 2.0 MCP Server (stdio transport).

Security boundaries (Fixes Stage 0 Finding F-05):
  - Canonical path containment within `allowed_root` (blocks path traversal `../` & `/etc/...`)
  - Maximum file size guard (`max_bytes`, default 25 MB)
  - Optional JSONL audit log of every tool call
  - Read-only analytical posture: every response includes `human_approval_required: true`
    and `direct_grid_control: false`.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__
from .bess import size_bess
from .compliance import build_compliance_report
from .forecasting import forecast_power
from .grid_physics import analyze_grid_impact, compare_mitigations
from .ingestion import validate_trace
from .io_utils import compute_risk_score, load_jobs, load_profile, load_trace
from .nerc import build_nerc_report
from .spectral import analyze_spectral
from .stagger import optimize_phase_stagger
from .tournament import run_algorithm_tournament
from .workload import analyze_jobs_synchronization
from .time_domain import analyze_time_domain


MAX_FILE_BYTES = 25 * 1024 * 1024  # 25 MB safety cap


TOOLS: List[Dict[str, object]] = [
    {
        "name": "watt_osc_analyze",
        "description": "Audit a power trace (CSV/JSON) for 0.1-20 Hz oscillations, dP/dt ramps, STFT drift, and Haar MRA.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "profile": {"type": "string", "default": "balanced"},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_validate_trace",
        "description": "Run strict telemetry quality checks (NaN/Inf, negative MW, gaps, clock jitter, outliers).",
        "inputSchema": {
            "type": "object",
            "properties": {"trace_path": {"type": "string"}},
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_stagger",
        "description": "Compute constrained zero-waste phase-shift offsets across co-located AI training jobs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs_path": {"type": "string"},
                "method": {"type": "string", "default": "auto"},
                "search_steps": {"type": "integer", "default": 32},
            },
            "required": ["jobs_path"],
        },
    },
    {
        "name": "watt_osc_bess_size",
        "description": "Size physically constrained single-chemistry & hybrid (Supercap + LFP) BESS with 10-yr TCO.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "target_ramp_mw_per_s": {"type": "number", "default": 5.0},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_grid_impact",
        "description": "Compute weak-grid SCR, X/R-aware dV/V%, THDL%, spectral entropy, and padding waste.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "short_circuit_mva": {"type": "number", "default": 1000.0},
                "power_factor": {"type": "number", "default": 0.95},
                "x_over_r": {"type": "number", "default": 10.0},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_forecast",
        "description": "Forecast upcoming power peaks with AR(p)/Holt/Kalman held-out validation and CUSUM change-points.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "horizon_steps": {"type": "integer", "default": 10},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_compare_mitigations",
        "description": "Compare No Mitigation vs Padding vs Brute-Force BESS vs watt-osc Stagger + Hybrid BESS.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs_path": {"type": "string"},
                "target_ramp_mw_per_s": {"type": "number", "default": 5.0},
                "electricity_usd_per_mwh": {"type": "number", "default": 65.0},
            },
            "required": ["jobs_path"],
        },
    },
    {
        "name": "watt_osc_compliance_report",
        "description": "Generate multi-standard readiness packet (NERC L3 / IEEE 519 / IEEE 2800 / IEC 61000-4-30).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "capacity_mw": {"type": "number", "default": 100.0},
                "voltage_kv": {"type": "number", "default": 230.0},
                "profile": {"type": "string", "default": "balanced"},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_nerc_report",
        "description": "Generate NERC Level 3 Alert large-load readiness scorecard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "capacity_mw": {"type": "number", "default": 100.0},
                "voltage_kv": {"type": "number", "default": 230.0},
                "profile": {"type": "string", "default": "balanced"},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_scientific_audit",
        "description": "Run the executable scientific claim verification, README MathJax lint, and 7-vector adversarial suite.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "watt_osc_algorithm_tournament",
        "description": "Run the constraint-gated multi-algorithm optimization tournament on a multi-job JSON file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs_path": {"type": "string", "description": "Path to multi-job JSON inside allowed root."},
            },
            "required": ["jobs_path"],
        },
    },
    {
        "name": "watt_osc_sync_risk",
        "description": "Compute pairwise multi-job power synchronization correlation and risk level.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs_path": {"type": "string", "description": "Path to multi-job JSON inside allowed root."},
            },
            "required": ["jobs_path"],
        },
    },
]


def _resolve_safe_path(raw_path: str, allowed_root: Optional[Path] = None, max_bytes: int = MAX_FILE_BYTES) -> Path:
    """Enforce path-traversal containment and file-size bounds."""
    p = Path(raw_path).resolve()
    if allowed_root is not None:
        root = allowed_root.resolve()
        try:
            p.relative_to(root)
        except ValueError as exc:
            raise PermissionError(
                f"Access denied: '{raw_path}' escapes allowed root '{root}'."
            ) from exc
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(f"File not found: {raw_path}")
    size = p.stat().st_size
    if size > max_bytes:
        raise ValueError(f"File exceeds {max_bytes:,} byte safety limit ({size:,} bytes).")
    return p


def _handle_tool_call(
    name: str,
    args: Dict[str, object],
    allowed_root: Optional[Path] = None,
) -> Dict[str, object]:
    out: Dict[str, object]
    if name == "watt_osc_analyze":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        trace = load_trace(fp)
        profile = load_profile(str(args.get("profile", "balanced")))
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        findings = t_find + s_find
        out = {
            "risk_score": compute_risk_score(findings),
            "time_domain": t_sum,
            "spectral": s_sum,
            "findings": [f.to_dict() for f in findings],
        }
    elif name == "watt_osc_validate_trace":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        out = validate_trace(load_trace(fp))
    elif name == "watt_osc_stagger":
        fp = _resolve_safe_path(str(args["jobs_path"]), allowed_root)
        jobs, fs = load_jobs(fp)
        out = optimize_phase_stagger(
            jobs,
            fs,
            search_steps=int(args.get("search_steps", 32)),
            method=str(args.get("method", "auto")),
        )
        out.pop("baseline_waveform_mw", None)
        out.pop("optimized_waveform_mw", None)
    elif name == "watt_osc_bess_size":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        out = size_bess(load_trace(fp), target_ramp_mw_per_s=float(args.get("target_ramp_mw_per_s", 5.0)))
    elif name == "watt_osc_grid_impact":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        out = analyze_grid_impact(
            load_trace(fp),
            short_circuit_mva=float(args.get("short_circuit_mva", 1000.0)),
            power_factor=float(args.get("power_factor", 0.95)),
            x_over_r=float(args.get("x_over_r", 10.0)),
        )
    elif name == "watt_osc_forecast":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        out = forecast_power(load_trace(fp), horizon_steps=int(args.get("horizon_steps", 10)))
    elif name == "watt_osc_compare_mitigations":
        fp = _resolve_safe_path(str(args["jobs_path"]), allowed_root)
        jobs, fs = load_jobs(fp)
        out = compare_mitigations(
            jobs,
            fs,
            target_ramp_mw_per_s=float(args.get("target_ramp_mw_per_s", 5.0)),
            electricity_usd_per_mwh=float(args.get("electricity_usd_per_mwh", 65.0)),
        )
    elif name == "watt_osc_compliance_report":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        trace = load_trace(fp)
        profile = load_profile(str(args.get("profile", "balanced")))
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        out = build_compliance_report(
            trace, t_sum, s_sum, t_find + s_find,
            capacity_mw=float(args.get("capacity_mw", 100.0)),
            voltage_kv=float(args.get("voltage_kv", 230.0)),
        )
    elif name == "watt_osc_nerc_report":
        fp = _resolve_safe_path(str(args["trace_path"]), allowed_root)
        trace = load_trace(fp)
        profile = load_profile(str(args.get("profile", "balanced")))
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        out = build_nerc_report(
            trace, t_sum, s_sum, t_find + s_find,
            capacity_mw=float(args.get("capacity_mw", 100.0)),
            voltage_kv=float(args.get("voltage_kv", 230.0)),
        )
    elif name == "watt_osc_scientific_audit":
        from .scientific_audit import run_scientific_audit
        out = run_scientific_audit(allowed_root)
    elif name == "watt_osc_algorithm_tournament":
        fp = _resolve_safe_path(str(args["jobs_path"]), allowed_root)
        jobs, sr = load_jobs(fp)
        out = run_algorithm_tournament(jobs, sr)
    elif name == "watt_osc_sync_risk":
        fp = _resolve_safe_path(str(args["jobs_path"]), allowed_root)
        jobs, sr = load_jobs(fp)
        out = analyze_jobs_synchronization(jobs, sr)
    else:
        raise ValueError(f"Unknown MCP tool: {name}")

    out["_safety_boundary"] = {
        "direct_grid_control": False,
        "human_approval_required": True,
        "advisory_only": True,
    }
    return out


def serve_stdio(allowed_root: Optional[Path] = None, audit_log: Optional[Path] = None) -> int:
    """Run sandboxed synchronous line-delimited JSON-RPC 2.0 MCP loop on stdin/stdout."""
    root = allowed_root if allowed_root is not None else Path.cwd()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue

        msg_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {}) or {}

        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "watt-osc", "version": __version__},
                },
            }
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
        elif method == "tools/call":
            t0 = time.monotonic()
            tool_name = str(params.get("name", ""))
            tool_args = dict(params.get("arguments", {}) or {})
            try:
                payload = _handle_tool_call(tool_name, tool_args, allowed_root=root)
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                        "isError": False,
                    },
                }
                status = "ok"
            except Exception as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }
                status = f"error:{type(exc).__name__}"

            if audit_log is not None:
                entry = {
                    "ts": round(time.time(), 3),
                    "tool": tool_name,
                    "status": status,
                    "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
                }
                with audit_log.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry) + "\n")
        elif msg_id is None:
            continue
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    return 0
