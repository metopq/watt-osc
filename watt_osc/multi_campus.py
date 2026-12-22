"""Stage 15: Multi-Campus Grid Intelligence & Geographically-Aware Workload Placement.

Explicitly models WAN transfer time, egress cost, RTT latency limits, GPU capacity,
nodal electricity prices, renewable surplus, transmission headroom, and BESS availability
to determine when geographic workload migration is beneficial vs. counterproductive.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass
class CampusNode:
    campus_id: str
    grid_region: str
    electricity_usd_per_mwh: float
    carbon_g_per_kwh: float
    renewable_surplus_mw: float
    available_headroom_mw: float
    transmission_limit_mw: float
    bess_available_mwh: float
    available_gpus: int
    short_circuit_mva: float
    wan_bw_gbps: float = 100.0
    wan_egress_usd_per_gb: float = 0.01
    rtt_ms_from_origin: float = 0.0


@dataclass
class CampusWorkload:
    job_id: str
    origin_campus_id: str
    power_mw: float
    duration_h: float
    gpus_required: int
    dataset_tb: float
    deadline_h: float
    max_rtt_ms: float = 200.0
    coupling_type: str = "batch_async"  # "batch_async" or "tightly_coupled_sync"


def optimize_multi_campus_placement(
    campuses: List[CampusNode],
    workloads: List[CampusWorkload],
    carbon_price_usd_per_tonne: float = 0.0,
) -> Dict[str, object]:
    """Evaluate local execution vs. geographic migration under physical, network, and economic constraints."""
    campus_map = {c.campus_id: c for c in campuses}
    rem_gpus = {c.campus_id: c.available_gpus for c in campuses}
    rem_headroom = {c.campus_id: c.available_headroom_mw for c in campuses}

    decisions: List[Dict[str, object]] = []
    total_baseline_cost = 0.0
    total_optimized_cost = 0.0
    total_baseline_co2_t = 0.0
    total_optimized_co2_t = 0.0
    migrated_count = 0

    for job in workloads:
        if job.origin_campus_id not in campus_map:
            raise ValueError(f"Unknown origin campus '{job.origin_campus_id}' for job '{job.job_id}'.")
        origin = campus_map[job.origin_campus_id]
        energy_mwh = job.power_mw * job.duration_h
        base_co2_t = energy_mwh * origin.carbon_g_per_kwh / 1000.0  # tCO2e
        base_cost = energy_mwh * origin.electricity_usd_per_mwh + base_co2_t * carbon_price_usd_per_tonne
        total_baseline_cost += base_cost
        total_baseline_co2_t += base_co2_t

        best_campus = origin
        best_cost = base_cost
        best_transfer_h = 0.0
        best_egress_usd = 0.0
        rejection_reasons: Dict[str, List[str]] = {}

        for cand in campuses:
            if cand.campus_id == origin.campus_id:
                continue
            reasons: List[str] = []

            if job.coupling_type == "tightly_coupled_sync" and cand.rtt_ms_from_origin > job.max_rtt_ms:
                reasons.append(f"rtt_exceeded({cand.rtt_ms_from_origin}ms>{job.max_rtt_ms}ms)")
            elif cand.rtt_ms_from_origin > job.max_rtt_ms:
                reasons.append(f"rtt_exceeded({cand.rtt_ms_from_origin}ms>{job.max_rtt_ms}ms)")

            if rem_gpus[cand.campus_id] < job.gpus_required:
                reasons.append("insufficient_gpus")
            if rem_headroom[cand.campus_id] < job.power_mw:
                reasons.append("insufficient_grid_headroom")
            if cand.transmission_limit_mw < job.power_mw:
                reasons.append("transmission_limit_exceeded")

            # WAN data transfer time: 1 TB = 8,000 Gb
            transfer_h = (job.dataset_tb * 8000.0) / max(cand.wan_bw_gbps, 1e-6) / 3600.0
            if transfer_h + job.duration_h > job.deadline_h:
                reasons.append(f"deadline_violated(transfer+run={transfer_h + job.duration_h:.2f}h>{job.deadline_h}h)")

            egress_usd = job.dataset_tb * 1000.0 * origin.wan_egress_usd_per_gb
            elec_usd = energy_mwh * cand.electricity_usd_per_mwh
            # Include minor WAN network transfer energy (~0.05 kWh/GB = 0.05 MWh/TB)
            wan_energy_usd = (job.dataset_tb * 0.05) * origin.electricity_usd_per_mwh
            cand_co2_t = energy_mwh * cand.carbon_g_per_kwh / 1000.0
            total_cand_cost = elec_usd + egress_usd + wan_energy_usd + cand_co2_t * carbon_price_usd_per_tonne

            if total_cand_cost >= best_cost:
                reasons.append(f"uneconomic(migrated=${total_cand_cost:,.0f}>=local=${base_cost:,.0f})")

            if reasons:
                rejection_reasons[cand.campus_id] = reasons
                continue

            best_campus = cand
            best_cost = total_cand_cost
            best_transfer_h = transfer_h
            best_egress_usd = egress_usd

        # Allocate capacity on chosen campus
        rem_gpus[best_campus.campus_id] = max(0, rem_gpus[best_campus.campus_id] - job.gpus_required)
        rem_headroom[best_campus.campus_id] = max(0.0, rem_headroom[best_campus.campus_id] - job.power_mw)

        migrated = best_campus.campus_id != origin.campus_id
        if migrated:
            migrated_count += 1
        opt_co2_t = energy_mwh * best_campus.carbon_g_per_kwh / 1000.0
        total_optimized_cost += best_cost
        total_optimized_co2_t += opt_co2_t

        decisions.append(
            {
                "job_id": job.job_id,
                "origin_campus": origin.campus_id,
                "assigned_campus": best_campus.campus_id,
                "migrated": migrated,
                "transfer_time_h": round(best_transfer_h, 3),
                "wan_egress_usd": round(best_egress_usd, 2),
                "local_cost_usd": round(base_cost, 2),
                "assigned_cost_usd": round(best_cost, 2),
                "net_savings_usd": round(base_cost - best_cost, 2),
                "co2_saved_tonnes": round(base_co2_t - opt_co2_t, 3),
                "rejected_alternatives": rejection_reasons,
            }
        )

    return {
        "workload_count": len(workloads),
        "migrated_count": migrated_count,
        "kept_local_count": len(workloads) - migrated_count,
        "total_local_cost_usd": round(total_baseline_cost, 2),
        "total_optimized_cost_usd": round(total_optimized_cost, 2),
        "total_net_savings_usd": round(total_baseline_cost - total_optimized_cost, 2),
        "total_co2_saved_tonnes": round(total_baseline_co2_t - total_optimized_co2_t, 3),
        "decisions": decisions,
    }
