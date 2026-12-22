"""Engine 1 — Advanced Signal Intelligence (FFT, Welch PSD, STFT, Haar MRA, interharmonics, drift).

Fixes Stage 0 Findings:
  - F-01: Computes exact time-domain AC RMS (eliminating the +24% zero-padded FFT Parseval overcount)
    and cross-verifies against the Parseval-normalized Welch PSD integral.
  - F-02: Uses DFT-even periodic Hann windows for spectral estimation (matching scipy.signal.welch
    to machine precision).
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .models import Finding, LimitProfile, TraceData


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def fft_radix2(samples: List[complex]) -> List[complex]:
    """Iterative Cooley-Tukey radix-2 FFT (requires power-of-two length)."""
    n = len(samples)
    if n <= 1:
        return list(samples)
    if n & (n - 1) != 0:
        raise ValueError(f"FFT length must be a power of 2, got {n}")

    a = list(samples)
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


def hann_window(n: int, periodic: bool = True) -> List[float]:
    """Hann window. Uses periodic (DFT-even) denominator `n` by default for spectral analysis."""
    if n <= 1:
        return [1.0] * n
    denom = float(n) if periodic else float(n - 1)
    return [0.5 * (1.0 - math.cos(2.0 * math.pi * i / denom)) for i in range(n)]


def compute_amplitude_spectrum(
    signal: List[float], sample_rate_hz: float
) -> Tuple[List[float], List[float]]:
    """Single-sided amplitude spectrum (MW) after DC removal and periodic Hann windowing."""
    n = len(signal)
    if n < 4 or sample_rate_hz <= 0:
        return [], []

    mean = sum(signal) / n
    centered = [x - mean for x in signal]
    win = hann_window(n, periodic=True)
    win_sum = sum(win) or 1.0
    windowed = [centered[i] * win[i] for i in range(n)]

    n_fft = _next_pow2(n)
    padded = [complex(x, 0.0) for x in windowed] + [0.0j] * (n_fft - n)
    spec = fft_radix2(padded)

    half = n_fft // 2
    freqs = [k * sample_rate_hz / n_fft for k in range(half + 1)]
    amps = [0.0] * (half + 1)
    for k in range(1, half):
        amps[k] = 2.0 * abs(spec[k]) / win_sum
    amps[half] = abs(spec[half]) / win_sum
    return freqs, amps


def compute_welch_psd(
    signal: List[float], sample_rate_hz: float, segment_len: Optional[int] = None
) -> Tuple[List[float], List[float]]:
    """Welch's averaged periodogram (MW^2/Hz) with 50% overlap and periodic Hann window."""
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
    win = hann_window(segment_len, periodic=True)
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


def compute_stft(
    signal: List[float],
    sample_rate_hz: float,
    window_len: int = 128,
    hop_len: Optional[int] = None,
) -> Dict[str, object]:
    """Short-Time Fourier Transform for non-stationary oscillation & frequency-drift tracking."""
    n = len(signal)
    if n < 16 or sample_rate_hz <= 0:
        return {"frames": [], "frequency_drift_hz": 0.0, "transient_burst_count": 0}

    w_len = 1
    while (w_len << 1) <= min(window_len, n):
        w_len <<= 1
    w_len = max(8, w_len)
    hop = max(1, hop_len if hop_len is not None else w_len // 2)
    win = hann_window(w_len, periodic=True)
    win_sum = sum(win) or 1.0
    half = w_len // 2
    freqs = [k * sample_rate_hz / w_len for k in range(half + 1)]

    frames: List[Dict[str, float]] = []
    dom_freqs: List[float] = []
    frame_energies: List[float] = []

    for start in range(0, n - w_len + 1, hop):
        chunk = signal[start : start + w_len]
        mean = sum(chunk) / w_len
        centered = [x - mean for x in chunk]
        frame_rms = math.sqrt(sum(x * x for x in centered) / w_len)
        windowed = [complex(centered[i] * win[i], 0.0) for i in range(w_len)]
        spec = fft_radix2(windowed)
        amps = [0.0] + [2.0 * abs(spec[k]) / win_sum for k in range(1, half)] + [abs(spec[half]) / win_sum]
        pk = max(range(1, half + 1), key=lambda k: amps[k])
        center_t = (start + 0.5 * w_len) / sample_rate_hz
        frames.append(
            {
                "time_s": round(center_t, 4),
                "dominant_freq_hz": round(freqs[pk], 4),
                "dominant_amp_mw": round(amps[pk], 4),
                "frame_ac_rms_mw": round(frame_rms, 4),
            }
        )
        if amps[pk] > 1e-4:
            dom_freqs.append(freqs[pk])
        frame_energies.append(frame_rms)

    drift_hz = (max(dom_freqs) - min(dom_freqs)) if len(dom_freqs) >= 2 else 0.0
    median_rms = sorted(frame_energies)[len(frame_energies) // 2] if frame_energies else 0.0
    bursts = sum(1 for e in frame_energies if median_rms > 1e-6 and e > 1.8 * median_rms)

    return {
        "window_len": w_len,
        "hop_len": hop,
        "frame_count": len(frames),
        "frequency_drift_hz": round(drift_hz, 4),
        "transient_burst_count": bursts,
        "frames": frames[:32],  # cap serialized frames for compact reports
    }


def haar_multiresolution(signal: List[float], sample_rate_hz: float, max_levels: int = 5) -> List[Dict[str, float]]:
    """Haar Discrete Wavelet Transform (DWT) multiresolution energy decomposition."""
    n = len(signal)
    if n < 4 or sample_rate_hz <= 0:
        return []
    mean = sum(signal) / n
    approx = [x - mean for x in signal]
    total_energy = sum(x * x for x in approx) or 1.0
    inv_sqrt2 = 1.0 / math.sqrt(2.0)

    levels: List[Dict[str, float]] = []
    for lvl in range(1, max_levels + 1):
        m = len(approx) // 2
        if m < 2:
            break
        nxt_approx = []
        detail = []
        for i in range(m):
            a = (approx[2 * i] + approx[2 * i + 1]) * inv_sqrt2
            d = (approx[2 * i] - approx[2 * i + 1]) * inv_sqrt2
            nxt_approx.append(a)
            detail.append(d)
        det_energy = sum(d * d for d in detail)
        f_high = sample_rate_hz / (2.0 ** lvl)
        f_low = sample_rate_hz / (2.0 ** (lvl + 1))
        levels.append(
            {
                "level": lvl,
                "band_hz_low": round(f_low, 4),
                "band_hz_high": round(f_high, 4),
                "detail_energy_pct": round(100.0 * det_energy / total_energy, 3),
                "detail_max_abs_mw": round(max(abs(d) for d in detail), 4),
            }
        )
        approx = nxt_approx
    return levels


def detect_interharmonics(peaks: List[Dict[str, float]], tol_ratio: float = 0.08) -> List[Dict[str, float]]:
    """Identify secondary spectral peaks that are non-integer multiples of the dominant tone."""
    if len(peaks) < 2:
        return []
    f0 = peaks[0]["frequency_hz"]
    if f0 <= 1e-6:
        return []
    interharmonics: List[Dict[str, float]] = []
    for pk in peaks[1:]:
        ratio = pk["frequency_hz"] / f0
        nearest = round(ratio)
        if nearest < 1 or abs(ratio - nearest) > tol_ratio:
            interharmonics.append(
                {
                    "frequency_hz": pk["frequency_hz"],
                    "amplitude_mw": pk["amplitude_mw"],
                    "ratio_to_fundamental": round(ratio, 4),
                }
            )
    return interharmonics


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
    """Evaluate single-sided FFT, Welch PSD, STFT, Haar MRA, interharmonics, and critical bands."""
    fs = trace.sample_rate_hz
    if not math.isfinite(fs) or fs <= 0.0:
        raise ValueError(f"sample_rate_hz must be finite and positive, got {fs}")
    nyquist = fs / 2.0
    n = len(trace.power_mw)
    if not all(math.isfinite(x) for x in trace.power_mw):
        raise ValueError("Non-finite (NaN/Inf) values detected in trace power_mw.")
    if n < 2:
        return {"nyquist_hz": round(nyquist, 4), "ac_rms_mw": 0.0, "welch_parseval_rms_mw": 0.0, "ac_ripple_pct": 0.0, "dominant_peaks": [], "interharmonics": [], "stft_summary": {"frame_count": 0, "frequency_drift_hz": 0.0, "transient_burst_count": 0}, "haar_mra_levels": [], "bands": []}, []
    mean_mw = trace.mean_mw if trace.mean_mw > 0 else 1.0

    freqs, amps = compute_amplitude_spectrum(trace.power_mw, fs)
    psd_freqs, psd_vals = compute_welch_psd(trace.power_mw, fs)
    stft_info = compute_stft(trace.power_mw, fs)
    mra_levels = haar_multiresolution(trace.power_mw, fs)

    findings: List[Finding] = []
    band_summaries: List[Dict[str, object]] = []

    # Sampling / aliasing check (WOSC-S01)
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

    # Exact time-domain AC RMS (Fixes Stage 0 Finding F-01)
    if n > 0:
        raw_mean = sum(trace.power_mw) / n
        ac_rms_mw = math.sqrt(sum((x - raw_mean) ** 2 for x in trace.power_mw) / n)
    else:
        ac_rms_mw = 0.0

    # Parseval cross-check from Welch PSD integral
    welch_var = 0.0
    for i in range(1, len(psd_freqs)):
        welch_var += 0.5 * (psd_vals[i - 1] + psd_vals[i]) * (psd_freqs[i] - psd_freqs[i - 1])
    welch_rms_mw = math.sqrt(max(0.0, welch_var))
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
    interharmonics = detect_interharmonics(peaks)

    summary: Dict[str, object] = {
        "nyquist_hz": round(nyquist, 4),
        "ac_rms_mw": round(ac_rms_mw, 4),
        "welch_parseval_rms_mw": round(welch_rms_mw, 4),
        "ac_ripple_pct": round(ripple_pct, 3),
        "dominant_peaks": peaks,
        "interharmonics": interharmonics,
        "stft_summary": {
            "frame_count": stft_info.get("frame_count", 0),
            "frequency_drift_hz": stft_info.get("frequency_drift_hz", 0.0),
            "transient_burst_count": stft_info.get("transient_burst_count", 0),
        },
        "haar_mra_levels": mra_levels,
        "bands": band_summaries,
    }
    return summary, findings
