"""Stage 14: Reproducible Real-World Validation Pipeline & Public Dataset Provenance Catalog."""

from __future__ import annotations

from typing import Dict, List

from .ingestion import validate_trace
from .models import PROFILES, TraceData
from .spectral import analyze_spectral
from .time_domain import analyze_time_domain

VALID_PROVENANCES = ("measured", "simulated", "synthetic")

PUBLIC_DATASET_CATALOG: List[Dict[str, object]] = [
    {
        "id": "ornl_gesl",
        "name": "ORNL Grid Event Signature Library (GESL)",
        "domain": "Bulk Power Grid PMU & Point-on-Wave (PoW)",
        "provenance": "measured",
        "license": "CC BY 4.0 (DOI: 10.1109/ACCESS.2024.3404886)",
        "url": "https://openenergyhub.ornl.gov/pages/home/",
        "sample_rate_hz": 60.0,
        "nyquist_hz": 30.0,
        "sub_synchronous_10_20hz_observable": True,
        "has_ai_job_schedules": False,
        "validation_gap": "Contains >2,500 labeled PMU/PoW grid disturbances but no paired AI cluster job schedules.",
    },
    {
        "id": "fingrid_frequency",
        "name": "Fingrid Open Data Historical Grid Frequency",
        "domain": "Nordic Synchronous Grid Frequency",
        "provenance": "measured",
        "license": "CC BY 4.0",
        "url": "https://data.fingrid.fi/en/dataset/frequency-historical-data",
        "sample_rate_hz": 10.0,
        "nyquist_hz": 5.0,
        "sub_synchronous_10_20hz_observable": False,
        "has_ai_job_schedules": False,
        "validation_gap": "0.1 s (10 Hz) resolution observes 0.1-2 Hz inter-area modes but cannot resolve 10-20 Hz sub-synchronous oscillations.",
    },
    {
        "id": "mit_supercloud_hpca2022",
        "name": "MIT Supercloud HPCA 2022 GPU Workload Telemetry",
        "domain": "Production HPC / AI GPU Telemetry (nvidia-smi / DCGM)",
        "provenance": "measured",
        "license": "Provider terms unverified — confirm redistribution rights with MIT Lincoln Laboratory before redistributing",
        "url": "https://dcc.mit.edu/",
        "sample_rate_hz": 10.0,
        "nyquist_hz": 5.0,
        "sub_synchronous_10_20hz_observable": False,
        "has_ai_job_schedules": True,
        "validation_gap": "100 ms nvidia-smi cadence (Nyquist 5 Hz) misses 10-20 Hz band and lacks substation POI 3-phase V/I waveforms.",
    },
    {
        "id": "alibaba_gpu_clusterdata",
        "name": "Alibaba GPU Cluster Traces (v2020 / v2023 / v2026)",
        "domain": "Hyperscale GPU Cluster Scheduling (up to 155,410 GPUs)",
        "provenance": "measured",
        "license": "Repository terms (verify OSS download license with Alibaba)",
        "url": "https://github.com/alibaba/clusterdata",
        "sample_rate_hz": 0.0,
        "nyquist_hz": 0.0,
        "sub_synchronous_10_20hz_observable": False,
        "has_ai_job_schedules": True,
        "validation_gap": "No electrical power (MW/W) channel documented; useful for scheduling topology, not electrical waveform validation.",
    },
    {
        "id": "google_power_data_2024",
        "name": "Google Power Data (2024 / Borg Power Domains)",
        "domain": "Production Data Center Power Utilization (57 Domains)",
        "provenance": "measured",
        "license": "CC BY 4.0 (per source documentation)",
        "url": "https://github.com/google/cluster-data",
        "sample_rate_hz": 0.0033,
        "nyquist_hz": 0.0017,
        "sub_synchronous_10_20hz_observable": False,
        "has_ai_job_schedules": False,
        "validation_gap": "Normalized power utilization at slow cadence; unsuitable for 0.1-20 Hz sub-synchronous spectral auditing.",
    },
    {
        "id": "nasa_pcoe_battery",
        "name": "NASA PCoE Li-Ion Battery Aging & Randomized Battery Datasets",
        "domain": "Electrochemical Cell Cycling & Degradation",
        "provenance": "measured",
        "license": "US Government Works / Public Domain (usa.gov/government-works)",
        "url": "https://data.nasa.gov/dataset/li-ion-battery-aging-datasets",
        "sample_rate_hz": 1.0,
        "nyquist_hz": 0.5,
        "sub_synchronous_10_20hz_observable": False,
        "has_ai_job_schedules": False,
        "validation_gap": "Cell-level lab cycling data validates aging curves, not utility-scale inverter/flywheel sub-second response.",
    },
]


def run_validation_pipeline(
    trace: TraceData,
    provenance: str,
    dataset_name: str,
    profile_name: str = "balanced",
) -> Dict[str, object]:
    """Run a reproducible validation audit with mandatory provenance separation & Nyquist checks."""
    if provenance not in VALID_PROVENANCES:
        raise ValueError(
            f"Invalid provenance '{provenance}'. Must be strictly one of {VALID_PROVENANCES}."
        )
    if profile_name not in PROFILES:
        raise ValueError(f"Unknown profile '{profile_name}'.")

    dq = validate_trace(trace, strict=False)
    fs = trace.sample_rate_hz
    nyquist = fs / 2.0 if fs > 0 else 0.0

    inter_area_ok = nyquist >= 2.0
    sub_sync_ok = nyquist >= 20.0

    result: Dict[str, object] = {
        "dataset_name": dataset_name,
        "provenance": provenance,
        "real_world_measured": provenance == "measured",
        "sample_count": len(trace.power_mw),
        "sample_rate_hz": fs,
        "nyquist_hz": round(nyquist, 4),
        "observability": {
            "inter_area_0_1_2hz_observable": inter_area_ok,
            "sub_synchronous_10_20hz_observable": sub_sync_ok,
        },
        "data_quality": dq,
    }

    if dq["valid"] and len(trace.power_mw) >= 2 and fs > 0:
        prof = PROFILES[profile_name]
        t_sum, t_find = analyze_time_domain(trace, prof)
        s_sum, s_find = analyze_spectral(trace, prof)
        result["audit_executed"] = True
        result["time_domain"] = t_sum
        result["spectral"] = {
            "ac_rms_mw": s_sum["ac_rms_mw"],
            "welch_parseval_rms_mw": s_sum["welch_parseval_rms_mw"],
            "dominant_peaks": s_sum["dominant_peaks"],
        }
        result["finding_count"] = len(t_find) + len(s_find)
    else:
        result["audit_executed"] = False
        result["finding_count"] = 0

    if provenance != "measured":
        result["provenance_notice"] = (
            f"Trace provenance is '{provenance}'; results MUST NOT be presented as real-world field measurements."
        )
    elif not sub_sync_ok:
        result["provenance_notice"] = (
            f"Measured trace Nyquist ({nyquist:.2f} Hz) is below 20 Hz; 10-20 Hz sub-synchronous validation gap applies."
        )
    else:
        result["provenance_notice"] = "Measured trace meets >=40 Hz DFR/PMU Nyquist requirement for 0.1-20 Hz audit."

    return result


def load_fingrid_csv(path: str, nominal_mw: float = 100.0, droop_mw_per_hz: float = 20.0) -> TraceData:
    """Parse Fingrid CC BY 4.0 0.1 s historical frequency CSV into a TraceData object.

    Accepts two-column CSV (timestamp_s_or_iso, frequency_hz) and maps frequency
    deviation onto an equivalent droop-response power trace for spectral validation,
    preserving exact 10 Hz sampling metadata.
    """
    import csv
    from pathlib import Path

    p = Path(path)
    ts: List[float] = []
    vals: List[float] = []
    with p.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        idx = 0
        for row in reader:
            if len(row) < 2:
                continue
            try:
                freq = float(row[-1])
            except ValueError:
                continue
            ts.append(round(idx * 0.1, 4))
            vals.append(max(0.0, nominal_mw + droop_mw_per_hz * (freq - 50.0)))
            idx += 1
    if len(vals) < 2:
        raise ValueError(f"Fingrid CSV '{path}' contained fewer than 2 valid frequency samples.")
    return TraceData(source=f"fingrid:{p.name}", timestamps_s=ts, power_mw=vals, sample_rate_hz=10.0)
