"""Command-line interface for watt-osc v1.1.0."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__
from .bess import size_bess
from .grid_physics import analyze_grid_impact, compare_mitigations
from .io_utils import compute_risk_score, load_jobs, load_profile, load_trace, save_trace_csv
from .mcp_server import serve_stdio
from .models import Finding
from .nerc import build_nerc_report
from .sarif import to_sarif
from .scheduler_patch import emit_scheduler_patch
from .simulator import simulate_trace
from .spectral import analyze_spectral
from .stagger import optimize_phase_stagger
from .time_domain import analyze_time_domain


def _write_out(text: str, output_path: Optional[str]) -> None:
    if output_path:
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    else:
        print(text)


def _format_analyze_text(payload: Dict[str, object]) -> str:
    lines: List[str] = []
    t = payload["time_domain"]
    s = payload["spectral"]
    lines.append(f"watt-osc v{__version__} | Risk Score: {payload['risk_score']}/100")
    lines.append(f"Profile: {payload['profile']} | Source: {payload['source']}")
    lines.append(
        f"Mean: {t['mean_mw']} MW | Peak: {t['peak_mw']} MW | "
        f"Swing: {t['dynamic_swing_pct']}% | Max |dP/dt|: {t['max_abs_ramp_mw_per_s']} MW/s | "
        f"AC Ripple: {s['ac_ripple_pct']}%"
    )
    findings = payload["findings"]
    if not findings:
        lines.append("Findings: NONE (trace satisfies all time & spectral limits).")
    else:
        lines.append(f"Findings ({len(findings)}):")
        for f in findings:
            lines.append(
                f"  [{f['severity'].upper()}] {f['rule_id']} {f['title']} — {f['message']}"
            )
    return "\n".join(lines)


def _should_fail(findings: List[Finding], fail_on: str) -> bool:
    mode = fail_on.lower()
    if mode == "none":
        return False
    if mode == "warning":
        return any(f.severity in ("error", "warning") for f in findings)
    return any(f.severity == "error" for f in findings)


def _cmd_analyze(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    profile = load_profile(args.profile)
    t_sum, t_find = analyze_time_domain(trace, profile)
    s_sum, s_find = analyze_spectral(trace, profile)
    findings = t_find + s_find
    risk_score = compute_risk_score(findings)

    payload: Dict[str, object] = {
        "version": __version__,
        "source": trace.source,
        "profile": profile.name,
        "risk_score": risk_score,
        "finding_count": len(findings),
        "time_domain": t_sum,
        "spectral": s_sum,
        "findings": [f.to_dict() for f in findings],
    }

    if args.format == "sarif":
        rendered = json.dumps(to_sarif(findings, trace.source), indent=2)
    elif args.format == "json":
        rendered = json.dumps(payload, indent=2)
    else:
        rendered = _format_analyze_text(payload)

    _write_out(rendered, args.output)

    if args.github_output:
        gp = Path(args.github_output)
        with gp.open("a", encoding="utf-8") as fh:
            fh.write(f"risk_score={risk_score}\n")
            fh.write(f"finding_count={len(findings)}\n")

    return 1 if _should_fail(findings, args.fail_on) else 0


def _cmd_stagger(args: argparse.Namespace) -> int:
    jobs, fs = load_jobs(args.jobs)
    result = optimize_phase_stagger(jobs, fs, search_steps=args.search_steps)
    if not args.include_waveforms:
        result.pop("baseline_waveform_mw", None)
        result.pop("optimized_waveform_mw", None)

    if args.format == "json":
        rendered = json.dumps(result, indent=2)
    else:
        b, o, r = result["baseline"], result["optimized"], result["reduction_pct"]
        lines = [
            f"watt-osc stagger | Jobs: {result['job_count']} | Energy Overhead: 0.0% (zero-waste)",
            f"  Dynamic Range: {b['dynamic_range_mw']} -> {o['dynamic_range_mw']} MW ({r['dynamic_range_mw']}% reduction)",
            f"  AC RMS:        {b['ac_rms_mw']} -> {o['ac_rms_mw']} MW ({r['ac_rms_mw']}% reduction)",
            f"  Max |dP/dt|:   {b['max_ramp_mw_per_s']} -> {o['max_ramp_mw_per_s']} MW/s ({r['max_ramp_mw_per_s']}% reduction)",
            f"  Peak Harmonic: {b['peak_harmonic_mw']} -> {o['peak_harmonic_mw']} MW ({r['peak_harmonic_mw']}% reduction)",
            "Optimal Phase Schedule:",
        ]
        for s in result["schedule"]:
            lines.append(
                f"  - {s['job_id']} ({s['rack_group']}): shift +{s['shift_s']} s ({s['shift_samples']} samples)"
            )
        rendered = "\n".join(lines)
    _write_out(rendered, args.output)
    return 0


def _cmd_bess(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    result = size_bess(
        trace,
        target_ramp_mw_per_s=args.target_ramp,
        round_trip_efficiency=args.efficiency,
        usable_soc_window=args.soc_window,
    )
    if args.format == "json":
        rendered = json.dumps(result, indent=2)
    else:
        rendered = (
            f"watt-osc bess-size | Target |dP/dt|: {result['target_ramp_mw_per_s']} MW/s\n"
            f"  Rated Power:      {result['rated_power_mw']} MW\n"
            f"  Usable Energy:    {result['usable_energy_mwh']} MWh\n"
            f"  Nameplate Energy: {result['nameplate_energy_mwh']} MWh (C-rate {result['effective_c_rate']}C)\n"
            f"  Recommended Tech: {result['recommended_technology']}\n"
            f"  Indicative CapEx: ${result['indicative_capex_usd']:,.0f}"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_grid_impact(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    res = analyze_grid_impact(
        trace,
        short_circuit_mva=args.sc_mva,
        power_factor=args.power_factor,
        electricity_usd_per_mwh=args.price_mwh,
    )
    if args.format == "json":
        rendered = json.dumps(res, indent=2)
    else:
        g, c, p = res["grid_strength"], res["spectral_coherence"], res["naive_padding_penalty"]
        rendered = (
            f"watt-osc grid-impact | SCR: {g['scr']} ({g['grid_class']})\n"
            f"  Estimated dV/V:     {g['estimated_dv_pct']}% | Flicker Proxy: {g['flicker_severity_proxy']}x\n"
            f"  THDL (0.1-20 Hz):   {c['thdl_pct_0_1_to_20hz']}% | Spectral Entropy: {c['spectral_entropy']} ({c['resonance_class']})\n"
            f"  Naive Padding Cost: +{p['extra_avg_mw_to_flatten']} MW avg ({p['annual_wasted_mwh']:,.1f} MWh/yr = ${p['annual_wasted_usd']:,.0f}/yr wasted)"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_compare_mitigations(args: argparse.Namespace) -> int:
    jobs, fs = load_jobs(args.jobs)
    res = compare_mitigations(
        jobs,
        fs,
        target_ramp_mw_per_s=args.target_ramp,
        electricity_usd_per_mwh=args.price_mwh,
        search_steps=args.search_steps,
    )
    if args.format == "json":
        rendered = json.dumps(res, indent=2)
    else:
        s = res["strategies"]
        adv = res["watt_osc_advantage"]
        rendered = (
            f"watt-osc compare-mitigations | {res['job_count']} jobs | Target |dP/dt|: {res['target_ramp_mw_per_s']} MW/s\n"
            f"  1. No Mitigation:             swing {s['1_no_mitigation']['dynamic_range_mw']} MW | ramp {s['1_no_mitigation']['max_ramp_mw_per_s']} MW/s\n"
            f"  2. Dummy-Kernel Padding:      +{s['2_dummy_kernel_padding']['energy_overhead_pct']}% energy | ${s['2_dummy_kernel_padding']['annual_energy_waste_usd']:,.0f}/yr WASTED\n"
            f"  3. Brute-Force BESS Only:     {s['3_brute_force_bess_only']['rated_power_mw']} MW | CapEx ${s['3_brute_force_bess_only']['bess_capex_usd']:,.0f}\n"
            f"  4. watt-osc Stagger + BESS:   0.0% waste | {s['4_watt_osc_stagger_plus_bess']['rated_power_mw']} MW | CapEx ${s['4_watt_osc_stagger_plus_bess']['bess_capex_usd']:,.0f}\n"
            f"  -> Savings: ${adv['bess_capex_saved_usd']:,.0f} BESS CapEx saved + ${adv['annual_padding_waste_avoided_usd']:,.0f}/yr avoided energy waste"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_emit_patch(args: argparse.Namespace) -> int:
    jobs, fs = load_jobs(args.jobs)
    stagger = optimize_phase_stagger(jobs, fs, search_steps=args.search_steps)
    rendered = emit_scheduler_patch(stagger["schedule"], fmt=args.format)
    _write_out(rendered, args.output)
    return 0


def _cmd_simulate(args: argparse.Namespace) -> int:
    trace = simulate_trace(
        scenario=args.scenario,
        duration_s=args.duration,
        sample_rate_hz=args.sample_rate,
        base_mw=args.base_mw,
    )
    save_trace_csv(trace, args.output)
    print(f"Wrote {len(trace.power_mw)} samples ({trace.duration_s:.1f} s @ {trace.sample_rate_hz:.1f} Hz) to {args.output}")
    return 0


def _cmd_nerc(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    profile = load_profile(args.profile)
    t_sum, t_find = analyze_time_domain(trace, profile)
    s_sum, s_find = analyze_spectral(trace, profile)
    report = build_nerc_report(
        trace=trace,
        time_summary=t_sum,
        spectral_summary=s_sum,
        findings=t_find + s_find,
        capacity_mw=args.capacity_mw,
        voltage_kv=args.voltage_kv,
    )
    if args.format == "json":
        rendered = json.dumps(report, indent=2)
    else:
        fac = report["facility"]
        lines = [
            f"watt-osc nerc-report | Status: {report['overall_status']} | Readiness: {report['readiness_score']}%",
            f"Facility: {fac['capacity_mw']} MW @ {fac['poi_voltage_kv']} kV | In-Scope: {fac['registration_in_scope']}",
        ]
        for c in report["checks"]:
            lines.append(f"  [{c['status']}] {c['id']}: {c['requirement']} ({c['evidence']})")
        rendered = "\n".join(lines)
    _write_out(rendered, args.output)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="watt-osc",
        description="Zero-dependency AI data center power-oscillation linter & grid-stability toolkit.",
    )
    parser.add_argument("--version", action="version", version=f"watt-osc {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ana = sub.add_parser("analyze", help="Audit a power trace (time + spectral FFT/Welch).")
    p_ana.add_argument("trace")
    p_ana.add_argument("--profile", default="balanced")
    p_ana.add_argument("--format", choices=("text", "json", "sarif"), default="text")
    p_ana.add_argument("--output")
    p_ana.add_argument("--fail-on", choices=("error", "warning", "none"), default="error")
    p_ana.add_argument("--github-output")
    p_ana.set_defaults(func=_cmd_analyze)

    p_stag = sub.add_parser("stagger", help="Compute zero-waste phase shifts to cancel harmonics.")
    p_stag.add_argument("jobs")
    p_stag.add_argument("--search-steps", type=int, default=32)
    p_stag.add_argument("--include-waveforms", action="store_true")
    p_stag.add_argument("--format", choices=("text", "json"), default="text")
    p_stag.add_argument("--output")
    p_stag.set_defaults(func=_cmd_stagger)

    p_bess = sub.add_parser("bess-size", help="Size minimum BESS/supercap buffer for residual ramp.")
    p_bess.add_argument("trace")
    p_bess.add_argument("--target-ramp", type=float, default=5.0)
    p_bess.add_argument("--efficiency", type=float, default=0.90)
    p_bess.add_argument("--soc-window", type=float, default=0.80)
    p_bess.add_argument("--format", choices=("text", "json"), default="text")
    p_bess.add_argument("--output")
    p_bess.set_defaults(func=_cmd_bess)

    p_grid = sub.add_parser("grid-impact", help="Analyze SCR, weak-grid dV/V%, THDL%, spectral entropy, and resonance.")
    p_grid.add_argument("trace")
    p_grid.add_argument("--sc-mva", type=float, default=1000.0)
    p_grid.add_argument("--power-factor", type=float, default=0.95)
    p_grid.add_argument("--price-mwh", type=float, default=65.0)
    p_grid.add_argument("--format", choices=("text", "json"), default="text")
    p_grid.add_argument("--output")
    p_grid.set_defaults(func=_cmd_grid_impact)

    p_cmp = sub.add_parser("compare-mitigations", help="Compare No Mitigation vs Padding vs BESS vs watt-osc Stagger+BESS.")
    p_cmp.add_argument("jobs")
    p_cmp.add_argument("--target-ramp", type=float, default=5.0)
    p_cmp.add_argument("--price-mwh", type=float, default=65.0)
    p_cmp.add_argument("--search-steps", type=int, default=32)
    p_cmp.add_argument("--format", choices=("text", "json"), default="text")
    p_cmp.add_argument("--output")
    p_cmp.set_defaults(func=_cmd_compare_mitigations)

    p_patch = sub.add_parser("emit-patch", help="Emit SLURM, Kubernetes, or ENV stagger manifests.")
    p_patch.add_argument("jobs")
    p_patch.add_argument("--format", choices=("env", "slurm", "k8s"), default="env")
    p_patch.add_argument("--search-steps", type=int, default=32)
    p_patch.add_argument("--output")
    p_patch.set_defaults(func=_cmd_emit_patch)

    p_sim = sub.add_parser("simulate", help="Generate synthetic AI data center power waveform CSV.")
    p_sim.add_argument("--scenario", choices=("dominion", "allreduce", "checkpoint", "healthy"), default="dominion")
    p_sim.add_argument("--duration", type=float, default=20.0)
    p_sim.add_argument("--sample-rate", type=float, default=50.0)
    p_sim.add_argument("--base-mw", type=float, default=100.0)
    p_sim.add_argument("--output", required=True)
    p_sim.set_defaults(func=_cmd_simulate)

    p_nerc = sub.add_parser("nerc-report", help="Generate NERC Level 3 Alert readiness scorecard.")
    p_nerc.add_argument("trace")
    p_nerc.add_argument("--profile", default="balanced")
    p_nerc.add_argument("--capacity-mw", type=float, default=100.0)
    p_nerc.add_argument("--voltage-kv", type=float, default=230.0)
    p_nerc.add_argument("--format", choices=("text", "json"), default="text")
    p_nerc.add_argument("--output")
    p_nerc.set_defaults(func=_cmd_nerc)

    p_mcp = sub.add_parser("mcp", help="Run JSON-RPC 2.0 MCP server over stdio.")
    p_mcp.set_defaults(func=lambda _args: serve_stdio())

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
