"""Core data structures, utility limit profiles, and rule catalog for watt-osc."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FrequencyBand:
    """Critical grid electromechanical or power-electronic oscillation band."""

    name: str
    rule_id: str
    f_low_hz: float
    f_high_hz: float
    max_amplitude_pct: float
    severity: str
    rationale: str


@dataclass(frozen=True)
class LimitProfile:
    """Time-domain and frequency-domain utility interconnection thresholds."""

    name: str
    max_ramp_mw_per_s: float
    max_dynamic_swing_pct: float
    max_crest_factor: float
    max_step_spike_pct: float
    bands: Tuple[FrequencyBand, ...]
    description: str


@dataclass
class TraceData:
    """Uniformly or near-uniformly sampled power trace in megawatts (MW)."""

    timestamps_s: List[float]
    power_mw: List[float]
    source: str
    sample_rate_hz: float
    metadata: Dict[str, object] = field(default_factory=dict)

    @property
    def duration_s(self) -> float:
        if len(self.timestamps_s) < 2:
            return 0.0
        return self.timestamps_s[-1] - self.timestamps_s[0]

    @property
    def mean_mw(self) -> float:
        return sum(self.power_mw) / len(self.power_mw) if self.power_mw else 0.0

    @property
    def peak_mw(self) -> float:
        return max(self.power_mw) if self.power_mw else 0.0

    @property
    def min_mw(self) -> float:
        return min(self.power_mw) if self.power_mw else 0.0


@dataclass
class JobWaveform:
    """Single AI training or inference job's power waveform on a shared bus."""

    job_id: str
    power_mw: List[float]
    priority: int = 1
    max_shift_s: float = 5.0
    rack_group: str = "default"
    gpu_count: int = 0
    deadline_s: Optional[float] = None
    idle_power_mw: Optional[float] = None


@dataclass
class Finding:
    """Single deterministic stability or compliance finding."""

    rule_id: str
    title: str
    severity: str  # "error" | "warning" | "note"
    domain: str  # "time" | "frequency" | "compliance" | "sampling"
    measured_value: float
    threshold_value: float
    unit: str
    message: str
    remediation: str
    timestamp_s: Optional[float] = None
    frequency_hz: Optional[float] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "rule_id": self.rule_id,
            "title": self.title,
            "severity": self.severity,
            "domain": self.domain,
            "measured_value": round(self.measured_value, 4),
            "threshold_value": round(self.threshold_value, 4),
            "unit": self.unit,
            "message": self.message,
            "remediation": self.remediation,
            "timestamp_s": round(self.timestamp_s, 4) if self.timestamp_s is not None else None,
            "frequency_hz": round(self.frequency_hz, 4) if self.frequency_hz is not None else None,
        }


DEFAULT_BANDS_BALANCED: Tuple[FrequencyBand, ...] = (
    FrequencyBand(
        name="inter_area_mode",
        rule_id="WOSC-F01",
        f_low_hz=0.1,
        f_high_hz=1.0,
        max_amplitude_pct=4.0,
        severity="error",
        rationale=(
            "Inter-area electromechanical oscillation band (0.1-1.0 Hz). "
            "Large synchronized training step cycles in this band can excite wide-area "
            "generator swings across regional interconnections."
        ),
    ),
    FrequencyBand(
        name="local_plant_mode",
        rule_id="WOSC-F02",
        f_low_hz=1.0,
        f_high_hz=5.0,
        max_amplitude_pct=3.5,
        severity="error",
        rationale=(
            "Local plant and intra-substation oscillation band (1.0-5.0 Hz). "
            "Matches typical LLM micro-batch / AllReduce cadence."
        ),
    ),
    FrequencyBand(
        name="sub_synchronous_mode",
        rule_id="WOSC-F03",
        f_low_hz=5.0,
        f_high_hz=20.0,
        max_amplitude_pct=2.0,
        severity="error",
        rationale=(
            "Sub-synchronous control interaction band (5.0-20.0 Hz), including the "
            "14.7-14.8 Hz sustained oscillation region observed in Dominion Energy "
            "synchrophasor measurements (2022-2023)."
        ),
    ),
    FrequencyBand(
        name="ultra_low_freq_mode",
        rule_id="WOSC-F04",
        f_low_hz=0.01,
        f_high_hz=0.1,
        max_amplitude_pct=8.0,
        severity="warning",
        rationale=(
            "Ultra-low-frequency checkpointing and phase-transition band (0.01-0.1 Hz). "
            "Stresses AGC/governor tracking and behind-the-meter gas turbines."
        ),
    ),
)


PROFILES: Dict[str, LimitProfile] = {
    "strict": LimitProfile(
        name="strict",
        max_ramp_mw_per_s=2.0,
        max_dynamic_swing_pct=10.0,
        max_crest_factor=1.12,
        max_step_spike_pct=5.0,
        bands=tuple(
            FrequencyBand(
                name=b.name,
                rule_id=b.rule_id,
                f_low_hz=b.f_low_hz,
                f_high_hz=b.f_high_hz,
                max_amplitude_pct=b.max_amplitude_pct * 0.6,
                severity=b.severity,
                rationale=b.rationale,
            )
            for b in DEFAULT_BANDS_BALANCED
        ),
        description="Tight weak-grid / islanded behind-the-meter utility interconnection limits.",
    ),
    "balanced": LimitProfile(
        name="balanced",
        max_ramp_mw_per_s=5.0,
        max_dynamic_swing_pct=20.0,
        max_crest_factor=1.22,
        max_step_spike_pct=10.0,
        bands=DEFAULT_BANDS_BALANCED,
        description="Standard hyperscale AI campus interconnection target (0.1-20 Hz harmonic caps).",
    ),
    "permissive": LimitProfile(
        name="permissive",
        max_ramp_mw_per_s=15.0,
        max_dynamic_swing_pct=35.0,
        max_crest_factor=1.40,
        max_step_spike_pct=20.0,
        bands=tuple(
            FrequencyBand(
                name=b.name,
                rule_id=b.rule_id,
                f_low_hz=b.f_low_hz,
                f_high_hz=b.f_high_hz,
                max_amplitude_pct=b.max_amplitude_pct * 1.75,
                severity="warning" if b.severity == "error" else b.severity,
                rationale=b.rationale,
            )
            for b in DEFAULT_BANDS_BALANCED
        ),
        description="Strong high-SCR bulk transmission node with dedicated BESS buffering.",
    ),
}
