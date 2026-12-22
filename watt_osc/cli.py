"""Command-line interface for watt-osc v2.0.0."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional

from . import __version__
from .bess import size_bess
from .compliance import build_compliance_report
from .forecasting import forecast_power
from .grid_physics import analyze_grid_impact, compare_mitigations
from .ingestion import validate_trace
from .io_utils import compute_risk_score, load_jobs, load_profile, load_trace, save_trace_csv
from .mcp_server import serve_stdio
from .models import Finding
from .nerc import build_nerc_report
from .sarif import to_sarif
from .scheduler_patch import emit_scheduler_patch
from .simulator import simulate_campus_twin, simulate_trace
from .spectral import analyze_spectral
from .scientific_audit import run_scientific_audit
from .stagger import optimize_phase_stagger
from .tournament import run_algorithm_tournament
from .workload import analyze_jobs_synchronization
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
        f"Swing: {t['dynamic_swing_pct']}% | Max |dP/dt|: {t['max_abs_ramp_mw_per_s']} MW/s "
        f"(1s rolling: {t['rolling_1s_ramp_mw_per_s']} MW/s) | AC Ripple: {s['ac_ripple_pct']}%"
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
    quality = validate_trace(trace, strict=args.strict_validation)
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
        "telemetry_quality": quality,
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


def _cmd_validate(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    quality = validate_trace(trace, strict=False)
    if args.format == "json":
        rendered = json.dumps(quality, indent=2)
    else:
        rendered = (
            f"watt-osc validate | Valid: {quality['valid']} | Samples: {quality['sample_count']} | "
            f"NaN/Inf: {quality['nan_or_inf_count']} | Gaps: {quality['gap_count']} | "
            f"Clock Jitter: {quality['clock_jitter_pct']}% | Outliers: {quality['outlier_count_4_5sigma']}"
        )
    _write_out(rendered, args.output)
    return 0 if quality["valid"] else 1


def _cmd_stagger(args: argparse.Namespace) -> int:
    jobs, fs = load_jobs(args.jobs)
    result = optimize_phase_stagger(
        jobs,
        fs,
        search_steps=args.search_steps,
        method=args.method,
        periodic=not args.non_periodic,
        peak_cap_mw=args.peak_cap,
    )
    if not args.include_waveforms:
        result.pop("baseline_waveform_mw", None)
        if not args.output:
            result.pop("optimized_waveform_mw", None)

    if args.format == "json":
        rendered = json.dumps(result, indent=2)
    else:
        b, o, r = result["baseline"], result["optimized"], result["reduction_pct"]
        lines = [
            f"watt-osc stagger ({result['method']}) | Jobs: {result['job_count']} | Energy Overhead: {result['energy_overhead_pct']}%",
            f"  Dynamic Range: {b['dynamic_range_mw']} -> {o['dynamic_range_mw']} MW ({r['dynamic_range_mw']}% reduction)",
            f"  AC RMS:        {b['ac_rms_mw']} -> {o['ac_rms_mw']} MW ({r['ac_rms_mw']}% reduction)",
            f"  Max |dP/dt|:   {b['max_ramp_mw_per_s']} -> {o['max_ramp_mw_per_s']} MW/s ({r['max_ramp_mw_per_s']}% reduction)",
            f"  Peak Harmonic: {b['peak_harmonic_mw']} -> {o['peak_harmonic_mw']} MW ({r['peak_harmonic_mw']}% reduction)",
            f"  Feasibility:   {result['feasibility_note']}",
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
            f"  Nameplate Energy: {result['nameplate_energy_mwh']} MWh (C-rate {result['effective_c_rate']}C <= {result['max_allowed_c_rate']}C ceiling, {result['sizing_regime']})\n"
            f"  Recommended Tech: {result['recommended_technology']}\n"
            f"  Indicative CapEx: ${result['indicative_capex_usd']:,.0f} | 10-yr Lifecycle TCO: ${result['lifecycle_tco_10yr_usd']:,.0f}"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_grid_impact(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    res = analyze_grid_impact(
        trace,
        short_circuit_mva=args.sc_mva,
        power_factor=args.power_factor,
        x_over_r=args.x_over_r,
        electricity_usd_per_mwh=args.price_mwh,
    )
    if args.format == "json":
        rendered = json.dumps(res, indent=2)
    else:
        g, c, p = res["grid_strength"], res["spectral_coherence"], res["naive_padding_penalty"]
        rendered = (
            f"watt-osc grid-impact | SCR: {g['scr']} ({g['grid_class']}, X/R={g['x_over_r_ratio']})\n"
            f"  Estimated dV/V:     {g['estimated_dv_pct']}% | Flicker Proxy: {g['flicker_severity_proxy']}x\n"
            f"  THDL (0.1-20 Hz):   {c['thdl_pct_0_1_to_20hz']}% | Spectral Entropy: {c['spectral_entropy']} ({c['resonance_class']})\n"
            f"  Naive Padding Cost: +{p['extra_avg_mw_to_flatten']} MW avg ({p['annual_wasted_mwh']:,.1f} MWh/yr = ${p['annual_wasted_usd']:,.0f}/yr wasted)"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_forecast(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    res = forecast_power(trace, horizon_steps=args.horizon)
    if args.format == "json":
        rendered = json.dumps(res, indent=2)
    else:
        bm = res["best_held_out_model"]
        m = res["held_out_metrics"][bm]
        rendered = (
            f"watt-osc forecast | Best Held-Out Model: {bm} (train={res['train_samples']}, test={res['held_out_test_samples']})\n"
            f"  Held-Out Error: MAE={m['mae_mw']} MW | RMSE={m['rmse_mw']} MW | MAPE={m['mape_pct']}% | PI95={m['pi95_coverage_pct']}%\n"
            f"  CUSUM Change-Points: {res['change_point_count']} | Forecast Peak: {res['predicted_peak_mw']} MW"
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
            f"watt-osc compare-mitigations ({res['optimizer_method']}) | {res['job_count']} jobs | Target |dP/dt|: {res['target_ramp_mw_per_s']} MW/s\n"
            f"  1. No Mitigation:             swing {s['1_no_mitigation']['dynamic_range_mw']} MW | ramp {s['1_no_mitigation']['max_ramp_mw_per_s']} MW/s\n"
            f"  2. Dummy-Kernel Padding:      +{s['2_dummy_kernel_padding']['energy_overhead_pct']}% energy | ${s['2_dummy_kernel_padding']['annual_energy_waste_usd']:,.0f}/yr WASTED\n"
            f"  3. Brute-Force BESS Only:     {s['3_brute_force_bess_only']['rated_power_mw']} MW ({s['3_brute_force_bess_only']['effective_c_rate']}C) | 10-yr TCO ${s['3_brute_force_bess_only']['lifecycle_tco_10yr_usd']:,.0f}\n"
            f"  4. watt-osc Stagger + BESS:   0.0% waste | {s['4_watt_osc_stagger_plus_bess']['rated_power_mw']} MW ({s['4_watt_osc_stagger_plus_bess']['effective_c_rate']}C) | 10-yr TCO ${s['4_watt_osc_stagger_plus_bess']['lifecycle_tco_10yr_usd']:,.0f}\n"
            f"  -> Savings: ${adv['lifecycle_tco_10yr_saved_usd']:,.0f} 10-yr BESS TCO saved + ${adv['annual_padding_waste_avoided_usd']:,.0f}/yr avoided energy waste"
        )
    _write_out(rendered, args.output)
    return 0


def _cmd_emit_patch(args: argparse.Namespace) -> int:
    jobs, fs = load_jobs(args.jobs)
    stagger = optimize_phase_stagger(jobs, fs, search_steps=args.search_steps, method=args.method)
    rendered = emit_scheduler_patch(stagger["schedule"], fmt=args.format)
    _write_out(rendered, args.output)
    return 0


def _cmd_simulate(args: argparse.Namespace) -> int:
    trace = simulate_trace(
        scenario=args.scenario,
        duration_s=args.duration,
        sample_rate_hz=args.sample_rate,
        base_mw=args.base_mw,
        noise_sigma_mw=args.noise,
    )
    save_trace_csv(trace, args.output)
    print(f"Wrote {len(trace.power_mw)} samples ({trace.duration_s:.1f} s @ {trace.sample_rate_hz:.1f} Hz) to {args.output}")
    return 0


def _cmd_twin(args: argparse.Namespace) -> int:
    twin = simulate_campus_twin(campuses=args.campuses, mw_per_campus=args.mw_per_campus)
    save_trace_csv(twin["aggregate_trace"], args.output)
    print(f"Wrote multi-campus digital twin ({args.campuses} campuses, {len(twin['net_substation_mw'])} samples) to {args.output}")
    return 0


def _cmd_compliance(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    profile = load_profile(args.profile)
    t_sum, t_find = analyze_time_domain(trace, profile)
    s_sum, s_find = analyze_spectral(trace, profile)
    report = build_compliance_report(trace, t_sum, s_sum, t_find + s_find, args.capacity_mw, args.voltage_kv)
    if args.format == "json":
        rendered = json.dumps(report, indent=2)
    else:
        lines = [f"watt-osc compliance | Status: {report['overall_status']} | Readiness: {report['readiness_score']}%"]
        for r in report["rules"]:
            lines.append(f"  [{r['result']}] {r['id']} ({r['status_type']}): {r['evidence']}")
        rendered = "\n".join(lines)
    _write_out(rendered, args.output)
    return 0


def _cmd_nerc(args: argparse.Namespace) -> int:
    trace = load_trace(args.trace)
    profile = load_profile(args.profile)
    t_sum, t_find = analyze_time_domain(trace, profile)
    s_sum, s_find = analyze_spectral(trace, profile)
    report = build_nerc_report(trace, t_sum, s_sum, t_find + s_find, args.capacity_mw, args.voltage_kv)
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



def _cmd_audit(args: argparse.Namespace) -> int:
    root = Path(args.repo_root).resolve() if args.repo_root else Path.cwd()
    res = run_scientific_audit(root)
    adv = res["adversarial_summary"]
    counts = res["claim_classification_counts"]
    text = json.dumps(res, indent=2) if args.format == "json" else (
        f"watt-osc Scientific Audit\n"
        f"  Passed:          {res['audit_passed']}\n"
        f"  Claims audited:  {sum(counts.values())} ({counts})\n"
        f"  Adversarial:     {adv['passed']}/{adv['total']}\n"
        f"  README MathJax:  {'CLEAN' if res['readme_mathjax_clean'] else 'ISSUES'}\n"
        f"  Issues:          {res['issue_count']}"
    )
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0 if res["audit_passed"] else 1


def _cmd_tournament(args: argparse.Namespace) -> int:
    jobs, sr = load_jobs(args.jobs_json)
    res = run_algorithm_tournament(jobs, sr)
    text = json.dumps(res, indent=2) if args.format == "json" else (
        f"watt-osc Algorithm Tournament\n"
        f"  Winner:          {res['winner']}\n"
        f"  Valid solvers:   {res['valid_algorithm_count']}/{len(res['rankings'])}\n"
        f"  Rejected:        {res['rejected_algorithm_count']}"
    )
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def _cmd_sync_risk(args: argparse.Namespace) -> int:
    jobs, sr = load_jobs(args.jobs_json)
    res = analyze_jobs_synchronization(jobs, sr)
    text = json.dumps(res, indent=2) if args.format == "json" else (
        f"watt-osc Workload Synchronization Risk\n"
        f"  Jobs analyzed:         {res['job_count']}\n"
        f"  Mean pairwise Pearson: {res['mean_pairwise_correlation']}\n"
        f"  Max pairwise Pearson:  {res['max_pairwise_correlation']}\n"
        f"  Synchronized pairs:    {len(res['synchronized_pairs'])}\n"
        f"  Risk level:            {res['risk_level']}"
    )
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="watt-osc",
        description="Zero-dependency AI data center power intelligence & grid-stability platform.",
    )
    parser.add_argument("--version", action="version", version=f"watt-osc {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ana = sub.add_parser("analyze", help="Audit a power trace (time + FFT/Welch/STFT/Haar MRA).")
    p_ana.add_argument("trace")
    p_ana.add_argument("--profile", default="balanced")
    p_ana.add_argument("--format", choices=("text", "json", "sarif"), default="text")
    p_ana.add_argument("--output")
    p_ana.add_argument("--fail-on", choices=("error", "warning", "none"), default="error")
    p_ana.add_argument("--strict-validation", action="store_true")
    p_ana.add_argument("--github-output")
    p_ana.set_defaults(func=_cmd_analyze)

    p_val = sub.add_parser("validate", help="Audit telemetry quality (NaN/Inf, gaps, clock jitter, outliers).")
    p_val.add_argument("trace")
    p_val.add_argument("--format", choices=("text", "json"), default="text")
    p_val.add_argument("--output")
    p_val.set_defaults(func=_cmd_validate)

    p_stag = sub.add_parser("stagger", help="Compute constrained zero-waste phase shifts across jobs.")
    p_stag.add_argument("jobs")
    p_stag.add_argument("--method", choices=("auto", "coordinate_descent", "simulated_annealing", "differential_evolution"), default="auto")
    p_stag.add_argument("--search-steps", type=int, default=32)
    p_stag.add_argument("--non-periodic", action="store_true")
    p_stag.add_argument("--peak-cap", type=float)
    p_stag.add_argument("--include-waveforms", action="store_true")
    p_stag.add_argument("--format", choices=("text", "json"), default="text")
    p_stag.add_argument("--output")
    p_stag.set_defaults(func=_cmd_stagger)

    p_bess = sub.add_parser("bess-size", help="Size physically constrained single & hybrid BESS (10-yr TCO).")
    p_bess.add_argument("trace")
    p_bess.add_argument("--target-ramp", type=float, default=5.0)
    p_bess.add_argument("--efficiency", type=float, default=0.90)
    p_bess.add_argument("--soc-window", type=float, default=0.80)
    p_bess.add_argument("--format", choices=("text", "json"), default="text")
    p_bess.add_argument("--output")
    p_bess.set_defaults(func=_cmd_bess)

    p_grid = sub.add_parser("grid-impact", help="Analyze SCR, X/R-aware dV/V%, THDL%, spectral entropy.")
    p_grid.add_argument("trace")
    p_grid.add_argument("--sc-mva", type=float, default=1000.0)
    p_grid.add_argument("--power-factor", type=float, default=0.95)
    p_grid.add_argument("--x-over-r", type=float, default=10.0)
    p_grid.add_argument("--price-mwh", type=float, default=65.0)
    p_grid.add_argument("--format", choices=("text", "json"), default="text")
    p_grid.add_argument("--output")
    p_grid.set_defaults(func=_cmd_grid_impact)

    p_fc = sub.add_parser("forecast", help="Run AR(p)/Holt/Kalman held-out forecast + CUSUM change-points.")
    p_fc.add_argument("trace")
    p_fc.add_argument("--horizon", type=int, default=10)
    p_fc.add_argument("--format", choices=("text", "json"), default="text")
    p_fc.add_argument("--output")
    p_fc.set_defaults(func=_cmd_forecast)

    p_cmp = sub.add_parser("compare-mitigations", help="Compare No Mitigation vs Padding vs BESS vs watt-osc Stagger+BESS.")
    p_cmp.add_argument("jobs")
    p_cmp.add_argument("--target-ramp", type=float, default=5.0)
    p_cmp.add_argument("--price-mwh", type=float, default=65.0)
    p_cmp.add_argument("--search-steps", type=int, default=32)
    p_cmp.add_argument("--format", choices=("text", "json"), default="text")
    p_cmp.add_argument("--output")
    p_cmp.set_defaults(func=_cmd_compare_mitigations)

    p_patch = sub.add_parser("emit-patch", help="Emit sanitized SLURM, Kubernetes, or ENV stagger manifests.")
    p_patch.add_argument("jobs")
    p_patch.add_argument("--method", choices=("auto", "coordinate_descent", "simulated_annealing", "differential_evolution"), default="auto")
    p_patch.add_argument("--format", choices=("env", "slurm", "k8s"), default="env")
    p_patch.add_argument("--search-steps", type=int, default=32)
    p_patch.add_argument("--output")
    p_patch.set_defaults(func=_cmd_emit_patch)

    p_sim = sub.add_parser("simulate", help="Generate synthetic AI data center power waveform CSV.")
    p_sim.add_argument("--scenario", choices=("dominion", "allreduce", "checkpoint", "healthy", "disconnect"), default="dominion")
    p_sim.add_argument("--duration", type=float, default=20.0)
    p_sim.add_argument("--sample-rate", type=float, default=50.0)
    p_sim.add_argument("--base-mw", type=float, default=100.0)
    p_sim.add_argument("--noise", type=float, default=0.0)
    p_sim.add_argument("--output", required=True)
    p_sim.set_defaults(func=_cmd_simulate)

    p_twin = sub.add_parser("twin", help="Run multi-campus digital twin simulation and export substation CSV.")
    p_twin.add_argument("--campuses", type=int, default=2)
    p_twin.add_argument("--mw-per-campus", type=float, default=80.0)
    p_twin.add_argument("--output", required=True)
    p_twin.set_defaults(func=_cmd_twin)

    p_comp = sub.add_parser("compliance", help="Generate multi-standard readiness packet (NERC/IEEE/IEC).")
    p_comp.add_argument("trace")
    p_comp.add_argument("--profile", default="balanced")
    p_comp.add_argument("--capacity-mw", type=float, default=100.0)
    p_comp.add_argument("--voltage-kv", type=float, default=230.0)
    p_comp.add_argument("--format", choices=("text", "json"), default="text")
    p_comp.add_argument("--output")
    p_comp.set_defaults(func=_cmd_compliance)

    p_nerc = sub.add_parser("nerc-report", help="Generate NERC Level 3 Alert readiness scorecard.")
    p_nerc.add_argument("trace")
    p_nerc.add_argument("--profile", default="balanced")
    p_nerc.add_argument("--capacity-mw", type=float, default=100.0)
    p_nerc.add_argument("--voltage-kv", type=float, default=230.0)
    p_nerc.add_argument("--format", choices=("text", "json"), default="text")
    p_nerc.add_argument("--output")
    p_nerc.set_defaults(func=_cmd_nerc)

    p_aud = sub.add_parser("audit", help="Run independent scientific claim, MathJax, and adversarial audit.")
    p_aud.add_argument("--repo-root", help="Repository root directory (default: CWD).")
    p_aud.add_argument("--format", choices=("text", "json"), default="text")
    p_aud.add_argument("--output")
    p_aud.set_defaults(func=_cmd_audit)

    p_trn = sub.add_parser("tournament", help="Run constraint-gated phase-optimization algorithm tournament.")
    p_trn.add_argument("jobs_json", help="Path to multi-job cluster JSON.")
    p_trn.add_argument("--format", choices=("text", "json"), default="text")
    p_trn.add_argument("--output")
    p_trn.set_defaults(func=_cmd_tournament)

    p_sync = sub.add_parser("sync-risk", help="Detect pairwise multi-job power synchronization risk.")
    p_sync.add_argument("jobs_json", help="Path to multi-job cluster JSON.")
    p_sync.add_argument("--format", choices=("text", "json"), default="text")
    p_sync.add_argument("--output")
    p_sync.set_defaults(func=_cmd_sync_risk)

    p_mcp = sub.add_parser("mcp", help="Run sandboxed JSON-RPC 2.0 MCP server over stdio.")
    p_mcp.add_argument("--allowed-root", help="Root directory sandbox for file reads (default: CWD).")
    p_mcp.add_argument("--audit-log", help="Optional JSONL path to log MCP tool invocations.")
    p_mcp.set_defaults(
        func=lambda a: serve_stdio(
            allowed_root=Path(a.allowed_root) if a.allowed_root else None,
            audit_log=Path(a.audit_log) if a.audit_log else None,
        )
    )

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"watt-osc: error: {exc}", file=sys.stderr)
        return 2
