# Stage 3 — Physics & Independent Numerical Verification

All checks executed on Python 3.11.2 against NumPy 2.1.3 and SciPy 1.15.2 via `benchmarks/run_benchmarks.py`:

| Invariant / Verification Check | v1.1.0 (Before) | v2.0.0 (After) | Independent Reference | Status |
| :--- | :--- | :--- | :--- | :---: |
| **AC RMS Parseval Accuracy** (`dominion` 20s @ 50 Hz) | `8.7679 MW` (**+24.00% err**) | **`7.0711 MW`** (`0.00% err`) | `np.std(p, ddof=0) = 7.071069 MW` | **FIXED** |
| **Welch PSD vs. `scipy.signal.welch`** (`nperseg=256`) | `0.1752%` rel diff | **`1.09e-15`** rel diff | `scipy.signal.welch` (machine epsilon) | **FIXED** |
| **Welch Parseval Integral RMS** | Not computed | **`7.0715 MW`** (`+0.006%`) | `7.071069 MW` | **VERIFIED** |
| **BESS Physical C-Rate Ceiling** (`dominion` 5 MW/s) | **`4,573.64C`** (impossible) | **`60.0C <= 60.0C`** (Flywheel) | Hard per-chemistry ceiling enforced | **FIXED** |
| **BESS Start-Sample Invariance** (peak vs. mean start) | **`3.32x`** bias ratio | **`0.9832x`** (`0.2347` vs `0.2308 MWh`) | Steady-state mean anchor | **FIXED** |
| **Circular Shift Energy Conservation** (8-job cluster) | `0.0%` | **`0.0%`** exact | $\sum P_{\text{opt}} \equiv \sum P_{\text{base}}$ | **VERIFIED** |
