"""Pure-Python spectral analysis: Hann window, iterative Radix-2 FFT, Welch PSD, band audit."""

from __future__ import annotations

import cmath
import math
from typing import Dict, List, Tuple

from .models import Finding, FrequencyBand, LimitProfile, TraceData


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def fft_radix2(samples: List[complex]) -> List[complex]:
    """Iterative Cooley-Tukey radix-2 FFT (power-of-two length)."""
    n = len(samples)
    if n <= 1:
        return list(samples)
    if n & (n - 1) != 0:
        raise ValueError(f"FFT length must be a power of 2, got {n}")

    a = list(samples)
    # Bit-reversal permutation
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            a[i], a[j] = a[j], a[i]

    length = 2
    while length <= n:
        half = length >> 1
        angle = -2.0 * math.pi / length
        w_len = complex(math.cos(angle), math.sin(angle))
        for start in range(0, n, length):
            w = 1.0 + 0.0j
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * w
                a[start + k] = u + v
                a[start + k + half] = u - v
                w *= w_len
        length <<= 1
    return a


def hann_window(n: int) -> List[float]:
    if n <= 1:
        return [1.0] * n
    return [0.5 * (1.0 - math.cos(2.0 * math.pi * i / (n - 1))) for i in range(n)]


def compute_amplitude_spectrum(
    signal: List[float], sample_rate_hz: float
) -> Tuple[List[float], List[float]]:
    """Single-sided amplitude spectrum (MW) after DC removal and Hann windowing."""
    n = len(signal)
    if n < 4 or sample_rate_hz <= 0:
        return [], []

    mean = sum(signal) / n
    centered = [x - mean for x in signal]
    win = hann_window(n)
    win_sum = sum(win) or 1.0
    windowed = [centered[i] * win[i] for i in range(n)]

    n_fft = _next_pow2(n)
    padded = [complex(x, 0.0) for x in windowed] + [0.0j] * (n_fft - n)
    spec = fft_radix2(padded)

    half = n_fft // 2
    freqs = [k * sample_rate_hz / n_fft for k in range(half + 1)]
    # Coherent gain correction (factor 2 for single-sided AC bins)
    amps = [0.0] * (half + 1)
    for k in range(1, half):
        amps[k] = 2.0 * abs(spec[k]) / win_sum
    amps[half] = abs(spec[half]) / win_sum
    return freqs, amps


def compute_welch_psd(
    signal: List[float], sample_rate_hz: float, segment_len: int | None = None
) -> Tuple[List[float], List[float]]:
    """Welch's averaged periodogram (MW^2/Hz) with 50% overlap and Hann window."""
    n = len(signal)
    if n < 8 or sample_rate_hz <= 0:
        return [], []

    if segment_len is None:
        seg = min(n, 1024)
        seg_pow2 = 1
        while (seg_pow2 << 1) <= seg:
            seg_pow2 <<= 1
        segment_len = max(8, seg_pow2)
    else:
        segment_len = _next_pow2(max(8, min(segment_len, n)))

    step = max(1, segment_len // 2)
    win = hann_window(segment_len)
    u_norm = sum(w * w for w in win) or 1.0
    half = segment_len // 2

    accum = [0.0] * (half + 1)
    count = 0
    for start in range(0, n - segment_len + 1, step):
        chunk = signal[start : start + segment_len]
        mean = sum(chunk) / segment_len
        windowed = [complex((chunk[i] - mean) * win[i], 0.0) for i in range(segment_len)]
        spec = fft_radix2(windowed)
        for k in range(half + 1):
            p = (abs(spec[k]) ** 2) / (sample_rate_hz * u_norm)
            if 0 < k < half:
                p *= 2.0
            accum[k] += p
        count += 1

    if count == 0:
        return [], []

    freqs = [k * sample_rate_hz / segment_len for k in range(half + 1)]
    psd = [val / count for val in accum]
    return freqs, psd


def dominant_peaks(
    freqs: List[float], amps: List[float], top_k: int = 5, min_freq_hz: float = 0.01
) -> List[Dict[str, float]]:
    """Extract top local-maximum harmonic peaks."""
    peaks: List[Tuple[float, float]] = []
    for i in range(1, len(freqs) - 1):
        if freqs[i] < min_freq_hz:
            continue
        if amps[i] >= amps[i - 1] and amps[i] >= amps[i + 1] and amps[i] > 0:
            peaks.append((freqs[i], amps[i]))
    peaks.sort(key=lambda item: item[1], reverse=True)
    return [
        {"frequency_hz": round(f, 4), "amplitude_mw": round(a, 4)}
        for f, a in peaks[:top_k]
    ]


def analyze_spectral(
    trace: TraceData, profile: LimitProfile
) -> Tuple[Dict[str, object], List[Finding]]:
    """Evaluate single-sided FFT, Welch PSD, THD-like metric, and critical bands."""
    fs = trace.sample_rate_hz
    nyquist = fs / 2.0
    mean_mw = trace.mean_mw if trace.mean_mw > 0 else 1.0
    freqs, amps = compute_amplitude_spectrum(trace.power_mw, fs)
    psd_freqs, psd_vals = compute_welch_psd(trace.power_mw, fs)

    findings: List[Finding] = []
    band_summaries: List[Dict[str, object]] = []

    # Sampling / aliasing check (DCGM/Kepler scrape trap: 1 Hz misses 0.5-20 Hz)
    if nyquist < 20.0:
        findings.append(
            Finding(
                rule_id="WOSC-S01",
                title="Insufficient sampling rate for 0.1-20 Hz oscillation detection",
                severity="warning",
                domain="sampling",
                measured_value=fs,
                threshold_value=40.0,
                unit="Hz",
                message=(
                    f"Trace sampled at {fs:.2f} Hz (Nyquist {nyquist:.2f} Hz). "
                    "Sub-synchronous modes up to 20 Hz (e.g., 14.7-14.8 Hz Dominion-class "
                    "oscillations) will alias or disappear."
                ),
                remediation=(
                    "Export telemetry at >= 40 Hz (50-100 Hz recommended) from PSU/PDU "
                    "meters or fast NVML/BMC sidecars rather than 1-15 s Prometheus scrapes."
                ),
            )
        )

    ac_energy = sum(a * a for a in amps[1:]) if len(amps) > 1 else 0.0
    ac_rms_mw = math.sqrt(ac_energy / 2.0) if ac_energy > 0 else 0.0
    ripple_pct = 100.0 * ac_rms_mw / mean_mw

    for band in profile.bands:
        if band.f_low_hz >= nyquist:
            band_summaries.append(
                {
                    "name": band.name,
                    "rule_id": band.rule_id,
                    "range_hz": [band.f_low_hz, band.f_high_hz],
                    "observable": False,
                    "peak_freq_hz": None,
                    "peak_amp_mw": 0.0,
                    "peak_amp_pct": 0.0,
                    "limit_pct": round(band.max_amplitude_pct, 3),
                    "band_rms_mw": 0.0,
                    "status": "unobservable",
                }
            )
            continue

        indices = [
            i for i, f in enumerate(freqs) if band.f_low_hz <= f <= min(band.f_high_hz, nyquist)
        ]
        if not indices:
            continue

        peak_idx = max(indices, key=lambda i: amps[i])
        peak_freq = freqs[peak_idx]
        peak_amp_mw = amps[peak_idx]
        peak_amp_pct = 100.0 * peak_amp_mw / mean_mw

        # Band RMS via Welch PSD trapezoidal integration
        psd_idx = [
            i
            for i, f in enumerate(psd_freqs)
            if band.f_low_hz <= f <= min(band.f_high_hz, nyquist)
        ]
        band_var = 0.0
        for j in range(1, len(psd_idx)):
            i0, i1 = psd_idx[j - 1], psd_idx[j]
            df = psd_freqs[i1] - psd_freqs[i0]
            band_var += 0.5 * (psd_vals[i0] + psd_vals[i1]) * df
        band_rms_mw = math.sqrt(max(0.0, band_var))

        status = "pass"
        if peak_amp_pct > band.max_amplitude_pct:
            status = band.severity
            findings.append(
                Finding(
                    rule_id=band.rule_id,
                    title=f"Excess oscillation energy in {band.name} ({band.f_low_hz}-{band.f_high_hz} Hz)",
                    severity=band.severity,
                    domain="frequency",
                    measured_value=peak_amp_pct,
                    threshold_value=band.max_amplitude_pct,
                    unit="% of mean MW",
                    message=(
                        f"Peak harmonic at {peak_freq:.3f} Hz reaches {peak_amp_mw:.2f} MW "
                        f"({peak_amp_pct:.2f}% of {mean_mw:.1f} MW mean), exceeding the "
                        f"{band.max_amplitude_pct:.2f}% limit. {band.rationale}"
                    ),
                    remediation=(
                        "Run `watt-osc stagger` to compute zero-waste phase offsets across "
                        "co-located jobs before adding rack-level BESS or dummy-kernel floor clamping."
                    ),
                    frequency_hz=peak_freq,
                )
            )

        band_summaries.append(
            {
                "name": band.name,
                "rule_id": band.rule_id,
                "range_hz": [band.f_low_hz, band.f_high_hz],
                "observable": True,
                "peak_freq_hz": round(peak_freq, 4),
                "peak_amp_mw": round(peak_amp_mw, 4),
                "peak_amp_pct": round(peak_amp_pct, 3),
                "limit_pct": round(band.max_amplitude_pct, 3),
                "band_rms_mw": round(band_rms_mw, 4),
                "status": status,
            }
        )

    peaks = dominant_peaks(freqs, amps, top_k=5)
    summary: Dict[str, object] = {
        "nyquist_hz": round(nyquist, 4),
        "ac_rms_mw": round(ac_rms_mw, 4),
        "ac_ripple_pct": round(ripple_pct, 3),
        "dominant_peaks": peaks,
        "bands": band_summaries,
    }
    return summary, findings
