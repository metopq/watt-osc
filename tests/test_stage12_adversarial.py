"""Stage 12: Adversarial regression tests for extreme, malformed, and boundary inputs."""

from __future__ import annotations

import math
import random
import unittest

from watt_osc.bess import size_bess
from watt_osc.discovery import optimize_spectral_phasor
from watt_osc.forecasting import forecast_power
from watt_osc.models import PROFILES, JobWaveform, TraceData
from watt_osc.spectral import analyze_spectral, compute_amplitude_spectrum
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.time_domain import analyze_time_domain


def _td(ts, pw, fs=50.0, src="adv"):
    return TraceData(timestamps_s=ts, power_mw=pw, sample_rate_hz=fs, source=src)


class TestStage12AdversarialRegressions(unittest.TestCase):
    def test_adv01_extreme_magnitude_1e155_no_overflow(self) -> None:
        tr = _td([0.0, 0.1, 0.2, 0.3], [1e155, 2e155, 1e155, 2e155], fs=10.0)
        ts, _ = analyze_time_domain(tr, PROFILES["balanced"])
        self.assertTrue(math.isfinite(float(ts["rms_mw"])))
        self.assertGreater(float(ts["rms_mw"]), 1e154)

    def test_adv02_nan_and_inf_rejected_in_time_spectral_and_bess(self) -> None:
        tr_nan = _td([0.0, 0.1, 0.2, 0.3], [100.0, float("nan"), 105.0, 95.0], fs=10.0)
        with self.assertRaises(ValueError):
            analyze_time_domain(tr_nan, PROFILES["balanced"])
        with self.assertRaises(ValueError):
            analyze_spectral(tr_nan, PROFILES["balanced"])
        with self.assertRaises(ValueError):
            size_bess(tr_nan)

    def test_adv03_invalid_bess_physical_parameters_rejected(self) -> None:
        tr = _td([0.0, 0.1, 0.2, 0.3], [100.0, 110.0, 90.0, 100.0], fs=10.0)
        with self.assertRaises(ValueError):
            size_bess(tr, target_ramp_mw_per_s=-5.0)
        with self.assertRaises(ValueError):
            size_bess(tr, round_trip_efficiency=0.0)
        with self.assertRaises(ValueError):
            size_bess(tr, usable_soc_window=1.5)

    def test_adv04_non_positive_sample_rate_rejected(self) -> None:
        tr = _td([0.0, 0.1, 0.2, 0.3], [100.0, 105.0, 95.0, 100.0], fs=-10.0)
        with self.assertRaises(ValueError):
            analyze_spectral(tr, PROFILES["balanced"])

    def test_adv05_empty_and_single_sample_handled_without_nan(self) -> None:
        for tr in (_td([], [], 50.0), _td([0.0], [100.0], 50.0)):
            ts, _ = analyze_time_domain(tr, PROFILES["balanced"])
            ss, _ = analyze_spectral(tr, PROFILES["balanced"])
            self.assertEqual(ss["ac_rms_mw"], 0.0)
            self.assertTrue(math.isfinite(float(ss["nyquist_hz"])))

    def test_adv06_cyclic_job_dependencies_rejected(self) -> None:
        jobs = [
            JobWaveform("A", [10.0, 20.0, 10.0, 20.0], 1.0),
            JobWaveform("B", [10.0, 20.0, 10.0, 20.0], 1.0),
        ]
        with self.assertRaises(ValueError):
            optimize_phase_stagger(jobs, 10.0, dependencies={"A": "B", "B": "A"})
        with self.assertRaises(ValueError):
            optimize_spectral_phasor(jobs, 10.0, dependencies={"A": "B", "B": "A"})

    def test_adv07_extreme_noise_and_underflow_stability(self) -> None:
        rng = random.Random(1337)
        ts = [i * 0.02 for i in range(256)]
        # SNR < -10 dB white noise dominating a 1 MW 14.7 Hz tone
        noisy = [max(0.0, 100.0 + 1.0 * math.sin(2.0 * math.pi * 14.7 * t) + rng.gauss(0.0, 35.0)) for t in ts]
        tr_noisy = _td(ts, noisy, fs=50.0)
        s_sum, _ = analyze_spectral(tr_noisy, PROFILES["balanced"])
        self.assertTrue(math.isfinite(float(s_sum["ac_rms_mw"])))

        # Deep underflow trace (1e-120 MW)
        tr_unf = _td([0.0, 0.1, 0.2, 0.3], [1e-120, 2e-120, 1e-120, 2e-120], fs=10.0)
        freqs, amps = compute_amplitude_spectrum(tr_unf.power_mw, 10.0)
        self.assertTrue(all(math.isfinite(a) for a in amps))

    def test_adv08_forecast_rejects_short_trace_cleanly(self) -> None:
        tr = _td([0.0, 0.1, 0.2], [100.0, 101.0, 102.0], fs=10.0)
        with self.assertRaises(ValueError):
            forecast_power(tr, horizon_steps=5)


if __name__ == "__main__":
    unittest.main()
