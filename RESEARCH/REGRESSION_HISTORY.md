# Stage 12 — Regression History

| Date | Version | ID | Subsystem | Root Cause | Fix & Verification |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-22 | v2.0.0 | F-01 | `spectral.py` | +24.00% Parseval AC RMS overcount from zero-padded Hann FFT | Exact time-domain AC RMS + Welch Parseval integral (`0.00%` error) |
| 2026-12-22 | v2.0.0 | F-02 | `spectral.py` | Symmetric vs periodic Hann Welch mismatch (`0.1752%`) | Periodic Hann default (`rel_diff = 1.088e-15` vs SciPy) |
| 2026-12-22 | v2.0.0 | F-03 | `bess.py` | Unbounded `4,573.64C` recommendation | Hard per-chemistry C-rate ceilings (`<=60C` Flywheel / `<=120C` Supercap) |
| 2026-12-22 | v2.0.0 | F-04 | `bess.py` | Start-sample bias (`3.32x` energy swing) | Steady-state `mean(P)` anchor (`0.9832x` ratio) |
| 2026-12-22 | v2.1.0 | ADV-01 | `time_domain.py`, `spectral.py` | Float64 overflow at `1e155` | Scale-invariant RMS & PSD normalization (`test_adv01`) |
| 2026-12-22 | v2.1.0 | ADV-02 | `time_domain.py`, `spectral.py`, `bess.py` | Silent `NaN`/`Inf` propagation | Strict `math.isfinite` entry guards (`test_adv02`) |
| 2026-12-22 | v2.1.0 | ADV-03 | `bess.py` | Negative ramp / zero efficiency accepted | Physical domain checks (`test_adv03`) |
| 2026-12-22 | v2.1.0 | ADV-04 | `spectral.py` | Negative `sample_rate_hz` accepted | Strict `fs > 0` check (`test_adv04`) |
| 2026-12-22 | v2.1.0 | ADV-05 | `spectral.py` | Empty / 1-sample trace edge case | Clean zero-valued finite summary (`test_adv05`) |
| 2026-12-22 | v2.1.0 | ADV-06 | `stagger.py`, `discovery.py` | Cyclic dependency graph masked | Explicit DAG cycle detector raising `ValueError` (`test_adv06`) |
