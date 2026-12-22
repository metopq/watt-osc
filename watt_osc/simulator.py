"""Synthetic AI data center waveform generator grounded in real 2024-2026 events."""

from __future__ import annotations

import math
from typing import Dict, List

from .models import TraceData


def simulate_trace(
    scenario: str = "dominion",
    duration_s: float = 20.0,
    sample_rate_hz: float = 50.0,
    base_mw: float = 100.0,
) -> TraceData:
    """Generate deterministic power waveforms for testing and CI smoke checks.

    Scenarios:
      - `dominion`: Sustained 14.75 Hz sub-synchronous oscillation + 0.5 Hz training beat
      - `allreduce`: Synchronized 2.0 Hz collective compute/comm square-like sawtooth
      - `checkpoint`: Large 0.1 Hz checkpoint drop/ramp swings
      - `healthy`: Well-staggered smooth cluster baseline (<1% ripple)
    """
    n = max(16, int(round(duration_s * sample_rate_hz)))
    dt = 1.0 / sample_rate_hz
    ts = [i * dt for i in range(n)]
    power: List[float] = []

    if scenario == "dominion":
        for t in ts:
            # 14.75 Hz Dominion-class mode (6% amp) + 0.5 Hz inter-area beat (8% amp)
            val = (
                base_mw
                + base_mw * 0.06 * math.sin(2.0 * math.pi * 14.75 * t)
                + base_mw * 0.08 * math.sin(2.0 * math.pi * 0.5 * t)
            )
            power.append(round(val, 4))
    elif scenario == "allreduce":
        for t in ts:
            # Synchronized 2.0 Hz compute->AllReduce valley->compute wave
            phase = (t * 2.0) % 1.0
            if phase < 0.72:
                val = base_mw * 1.12
            elif phase < 0.85:
                val = base_mw * 0.74
            else:
                val = base_mw * 1.05
            power.append(round(val, 4))
    elif scenario == "checkpoint":
        for t in ts:
            # Deep periodic checkpoint write dips every 10 s
            phase = t % 10.0
            if 4.0 <= phase < 6.0:
                val = base_mw * 0.55
            else:
                val = base_mw * 1.08
            power.append(round(val, 4))
    elif scenario == "healthy":
        for t in ts:
            val = (
                base_mw
                + base_mw * 0.004 * math.sin(2.0 * math.pi * 0.25 * t)
                + base_mw * 0.002 * math.sin(2.0 * math.pi * 1.7 * t)
            )
            power.append(round(val, 4))
    else:
        raise ValueError(
            f"Unknown scenario '{scenario}'. Choose: dominion, allreduce, checkpoint, healthy."
        )

    return TraceData(
        timestamps_s=ts,
        power_mw=power,
        source=f"simulated:{scenario}",
        sample_rate_hz=sample_rate_hz,
        metadata={"scenario": scenario, "base_mw": base_mw},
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
            # Realistic training step: heavy GEMM plateau followed by AllReduce dip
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
    return {
        "sample_rate_hz": sample_rate_hz,
        "jobs": jobs,
    }
