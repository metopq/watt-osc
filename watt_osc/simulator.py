"""Engine 7 — Deterministic Digital Twin & Multi-Campus Simulation Environment."""

from __future__ import annotations

import math
import random
from typing import Dict, List

from .models import TraceData


def simulate_trace(
    scenario: str = "dominion",
    duration_s: float = 20.0,
    sample_rate_hz: float = 50.0,
    base_mw: float = 100.0,
    noise_sigma_mw: float = 0.0,
    seed: int = 42,
) -> TraceData:
    """Generate deterministic power waveforms for testing, benchmarking, and digital twin studies."""
    n = max(16, int(round(duration_s * sample_rate_hz)))
    dt = 1.0 / sample_rate_hz
    ts = [i * dt for i in range(n)]
    rng = random.Random(seed)
    power: List[float] = []

    if scenario == "dominion":
        for t in ts:
            val = (
                base_mw
                + base_mw * 0.06 * math.sin(2.0 * math.pi * 14.75 * t)
                + base_mw * 0.08 * math.sin(2.0 * math.pi * 0.5 * t)
            )
            if noise_sigma_mw > 0:
                val += rng.gauss(0.0, noise_sigma_mw)
            power.append(round(max(0.0, val), 4))
    elif scenario == "allreduce":
        for t in ts:
            phase = (t * 2.0) % 1.0
            if phase < 0.72:
                val = base_mw * 1.12
            elif phase < 0.85:
                val = base_mw * 0.74
            else:
                val = base_mw * 1.05
            if noise_sigma_mw > 0:
                val += rng.gauss(0.0, noise_sigma_mw)
            power.append(round(max(0.0, val), 4))
    elif scenario == "checkpoint":
        for t in ts:
            phase = t % 10.0
            val = base_mw * 0.55 if (4.0 <= phase < 6.0) else base_mw * 1.08
            if noise_sigma_mw > 0:
                val += rng.gauss(0.0, noise_sigma_mw)
            power.append(round(max(0.0, val), 4))
    elif scenario == "healthy":
        for t in ts:
            val = (
                base_mw
                + base_mw * 0.004 * math.sin(2.0 * math.pi * 0.25 * t)
                + base_mw * 0.002 * math.sin(2.0 * math.pi * 1.7 * t)
            )
            if noise_sigma_mw > 0:
                val += rng.gauss(0.0, noise_sigma_mw)
            power.append(round(max(0.0, val), 4))
    elif scenario == "disconnect":
        for t in ts:
            # Simulates a PJM-style abrupt 65% load trip mid-trace
            val = base_mw if t < duration_s * 0.4 else base_mw * 0.35
            if noise_sigma_mw > 0:
                val += rng.gauss(0.0, noise_sigma_mw)
            power.append(round(max(0.0, val), 4))
    else:
        raise ValueError(
            f"Unknown scenario '{scenario}'. Choose: dominion, allreduce, checkpoint, healthy, disconnect."
        )

    return TraceData(
        timestamps_s=ts,
        power_mw=power,
        source=f"simulated:{scenario}",
        sample_rate_hz=sample_rate_hz,
        metadata={"scenario": scenario, "base_mw": base_mw, "noise_sigma_mw": noise_sigma_mw},
    )


def simulate_multi_job_cluster(
    job_count: int = 4,
    duration_s: float = 10.0,
    sample_rate_hz: float = 25.0,
    mw_per_job: float = 25.0,
    cycle_hz: float = 0.5,
) -> Dict[str, object]:
    """Build a synchronized multi-job cluster payload for `watt-osc stagger`."""
    n = max(16, int(round(duration_s * sample_rate_hz)))
    dt = 1.0 / sample_rate_hz
    jobs = []
    for j in range(job_count):
        wave = []
        for i in range(n):
            t = i * dt
            phase = (t * cycle_hz) % 1.0
            if phase < 0.65:
                p = mw_per_job * (1.08 + 0.03 * math.sin(2.0 * math.pi * 3.0 * t))
            elif phase < 0.88:
                p = mw_per_job * 0.68
            else:
                p = mw_per_job * 0.96
            wave.append(round(p, 4))
        jobs.append(
            {
                "job_id": f"llm-train-{j + 1:02d}",
                "rack_group": f"hall-a-pod-{j + 1}",
                "priority": 1,
                "max_shift_s": round(1.0 / cycle_hz, 3),
                "power_mw": wave,
            }
        )
    return {"sample_rate_hz": sample_rate_hz, "jobs": jobs}


def simulate_campus_twin(
    campuses: int = 2,
    mw_per_campus: float = 80.0,
    renewable_mw: float = 20.0,
    disturbance_at_s: float = 12.0,
    duration_s: float = 20.0,
    sample_rate_hz: float = 50.0,
    seed: int = 7,
) -> Dict[str, object]:
    """Multi-campus deterministic digital twin combining AI load, solar/wind variability, and fault trip."""
    n = max(32, int(round(duration_s * sample_rate_hz)))
    dt = 1.0 / sample_rate_hz
    ts = [i * dt for i in range(n)]
    rng = random.Random(seed)

    campus_traces: Dict[str, List[float]] = {}
    net_grid_mw = [0.0] * n
    for c in range(campuses):
        wave = []
        for i, t in enumerate(ts):
            ai_load = mw_per_campus * (
                1.0
                + 0.07 * math.sin(2.0 * math.pi * (0.5 + 0.1 * c) * t)
                + 0.04 * math.sin(2.0 * math.pi * 14.75 * t)
            )
            if c == 0 and disturbance_at_s <= t <= disturbance_at_s + 1.5:
                ai_load *= 0.45  # Ride-through partial trip
            ren = (renewable_mw / campuses) * (0.7 + 0.3 * math.sin(2.0 * math.pi * 0.05 * t))
            net = max(0.0, ai_load - ren + rng.gauss(0.0, 0.25))
            wave.append(round(net, 4))
            net_grid_mw[i] += net
        campus_traces[f"campus_{c + 1}"] = wave

    net_grid_mw = [round(v, 4) for v in net_grid_mw]
    return {
        "campuses": campuses,
        "sample_rate_hz": sample_rate_hz,
        "duration_s": duration_s,
        "disturbance_at_s": disturbance_at_s,
        "timestamps_s": ts,
        "net_substation_mw": net_grid_mw,
        "campus_traces_mw": campus_traces,
        "aggregate_trace": TraceData(ts, net_grid_mw, "digital_twin:multi_campus", sample_rate_hz),
    }
