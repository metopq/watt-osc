# Stage 4 — Experimental Benchmark Results & Methodology

## Environment & Methodology
- **Hardware / OS:** Linux 6.12.105+ (`x86_64`, 2 vCPUs), Python **3.11.2** (zero-dependency stdlib core)
- **Command:** `PYTHONPATH=. python3 benchmarks/run_benchmarks.py` (3 timed repetitions per case with `tracemalloc` peak memory)

## 1. Trace Scalability (`analyze_time_domain` + `analyze_spectral`)
| Dataset Size (50 Hz) | Mean Time (ms) | Median (ms) | Peak Memory (KB) |
| :--- | :---: | :---: | :---: |
| **1,000 samples (20 s)** | `145.2 ms` | `146.0 ms` | `217.7 KB` |
| **4,000 samples (80 s)** | `824.2 ms` | `831.5 ms` | `839.9 KB` |
| **16,000 samples (320 s)** | `3,963.3 ms` | `4,002.1 ms` | `3,334.3 KB` |

## 2. Phase Optimizer Comparison (8 Synchronized 15 MW LLM Jobs, 250 samples)
| Algorithm | Mean Time (ms) | Energy Overhead | Dynamic Range Reduction | AC RMS Reduction | Ramp Reduction | Peak Harmonic Reduction |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`simulated_annealing`** | **`235.2 ms`** | **`0.0%`** | **`80.40%`** | **`89.67%`** | `86.11%` | **`93.79%`** |
| **`differential_evolution`** | `422.9 ms` | `0.0%` | `76.42%` | `86.03%` | `85.97%` | `92.54%` |
| **`coordinate_descent`** | `985.7 ms` | `0.0%` | `80.39%` | `88.66%` | **`86.23%`** | `93.48%` |
| **`auto` (best of all 3)** | `1,622.6 ms` | `0.0%` | **`80.40%`** | **`89.67%`** | `86.11%` | **`93.79%`** |

*Finding:* Simulated Annealing ran **4.19x faster** than Coordinate Descent while achieving higher AC RMS and peak harmonic cancellation on the 8-job cluster.

## 3. Held-Out Forecasting Accuracy (`dominion` 1,000 samples: 800 train / 200 held-out test)
| Model | Held-Out MAE (MW) | Held-Out RMSE (MW) | Held-Out MAPE (%) | 95% PI Coverage |
| :--- | :---: | :---: | :---: | :---: |
| **`ar_yule_walker` (AR-6)** | **`0.0379`** | **`0.0431`** | **`0.038%`** | `100.0%` |
| **`kalman_1d`** | `4.9616` | `5.5331` | `4.990%` | `100.0%` |
| **`holt_double_exp`** | `4.9830` | `5.5374` | `5.010%` | `100.0%` |

*Honest note:* AR(6) dominates on smooth stationary multi-tone oscillations; on abrupt non-stationary step faults (`disconnect`), Holt/Kalman + CUSUM change-point alerts are required.

## 4. 4-Way Mitigation Economics (4 × 25 MW Cluster, Target `|dP/dt| = 5.0 MW/s`, `$65/MWh`)
- **Dynamic range reduced:** `−77.32%` | **AC RMS reduced:** `−85.37%` | **Max ramp reduced:** `−74.76%`
- **BESS power saved:** `31.30 MW` | **BESS CapEx saved:** `$10,173,410` | **10-Year Lifecycle TCO saved:** `$13,867,351`
- **Annual dummy-kernel padding waste avoided:** `$7,721,178/yr`
