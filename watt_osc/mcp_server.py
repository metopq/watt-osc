"""Zero-dependency JSON-RPC 2.0 MCP server (stdio transport) for AI SRE agents."""

from __future__ import annotations

import json
import sys
from typing import Dict, List

from . import __version__
from .bess import size_bess
from .grid_physics import analyze_grid_impact, compare_mitigations
from .io_utils import compute_risk_score, load_jobs, load_profile, load_trace
from .nerc import build_nerc_report
from .spectral import analyze_spectral
from .stagger import optimize_phase_stagger
from .time_domain import analyze_time_domain


TOOLS: List[Dict[str, object]] = [
    {
        "name": "watt_osc_analyze",
        "description": (
            "Audit an AI data center power trace (CSV/JSON) for 0.1-20 Hz oscillations, "
            "dP/dt ramp-rate breaches, crest factor, and dynamic swings."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string", "description": "Path to CSV or JSON power trace."},
                "profile": {
                    "type": "string",
                    "default": "balanced",
                    "description": "Utility profile name (strict, balanced, permissive) or JSON path.",
                },
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_stagger",
        "description": (
            "Compute zero-waste phase-shift offsets across co-located AI training jobs "
            "to cancel 0.1-20 Hz harmonics with 0% wasted energy."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "jobs_path": {"type": "string", "description": "Path to multi-job JSON payload."},
                "search_steps": {"type": "integer", "default": 32},
            },
            "required": ["jobs_path"],
        },
    },
    {
        "name": "watt_osc_bess_size",
        "description": "Calculate minimum MW/MWh/C-rate BESS or supercapacitor buffer for a trace.",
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
        "description": (
            "Compute weak-grid Short-Circuit Ratio (SCR), estimated voltage swing (dV/V %), "
            "THDL %, spectral entropy resonance class, and naive valley-padding waste."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "trace_path": {"type": "string"},
                "short_circuit_mva": {"type": "number", "default": 1000.0},
                "power_factor": {"type": "number", "default": 0.95},
            },
            "required": ["trace_path"],
        },
    },
    {
        "name": "watt_osc_compare_mitigations",
        "description": (
            "Compare No Mitigation vs. Dummy-Kernel Padding vs. Brute-Force BESS vs. "
            "watt-osc Zero-Waste Stagger + Residual BESS with exact dollar/MWh deltas."
        ),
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
        "name": "watt_osc_nerc_report",
        "description": "Generate NERC Level 3 Alert large-load readiness scorecard for a facility.",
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
]


def _handle_tool_call(name: str, args: Dict[str, object]) -> Dict[str, object]:
    if name == "watt_osc_analyze":
        trace = load_trace(str(args["trace_path"]))
        profile = load_profile(str(args.get("profile", "balanced")))
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        findings = t_find + s_find
        return {
            "risk_score": compute_risk_score(findings),
            "time_domain": t_sum,
            "spectral": s_sum,
            "findings": [f.to_dict() for f in findings],
        }
    if name == "watt_osc_stagger":
        jobs, fs = load_jobs(str(args["jobs_path"]))
        steps = int(args.get("search_steps", 32))
        result = optimize_phase_stagger(jobs, fs, search_steps=steps)
        result.pop("baseline_waveform_mw", None)
        result.pop("optimized_waveform_mw", None)
        return result
    if name == "watt_osc_bess_size":
        trace = load_trace(str(args["trace_path"]))
        target = float(args.get("target_ramp_mw_per_s", 5.0))
        return size_bess(trace, target_ramp_mw_per_s=target)
    if name == "watt_osc_grid_impact":
        trace = load_trace(str(args["trace_path"]))
        return analyze_grid_impact(
            trace,
            short_circuit_mva=float(args.get("short_circuit_mva", 1000.0)),
            power_factor=float(args.get("power_factor", 0.95)),
        )
    if name == "watt_osc_compare_mitigations":
        jobs, fs = load_jobs(str(args["jobs_path"]))
        return compare_mitigations(
            jobs,
            fs,
            target_ramp_mw_per_s=float(args.get("target_ramp_mw_per_s", 5.0)),
            electricity_usd_per_mwh=float(args.get("electricity_usd_per_mwh", 65.0)),
        )
    if name == "watt_osc_nerc_report":
        trace = load_trace(str(args["trace_path"]))
        profile = load_profile(str(args.get("profile", "balanced")))
        t_sum, t_find = analyze_time_domain(trace, profile)
        s_sum, s_find = analyze_spectral(trace, profile)
        return build_nerc_report(
            trace=trace,
            time_summary=t_sum,
            spectral_summary=s_sum,
            findings=t_find + s_find,
            capacity_mw=float(args.get("capacity_mw", 100.0)),
            voltage_kv=float(args.get("voltage_kv", 230.0)),
        )
    raise ValueError(f"Unknown MCP tool: {name}")


def serve_stdio() -> int:
    """Run synchronous line-delimited JSON-RPC 2.0 MCP loop on stdin/stdout."""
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
            try:
                payload = _handle_tool_call(
                    str(params.get("name", "")),
                    dict(params.get("arguments", {}) or {}),
                )
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    },
                }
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
