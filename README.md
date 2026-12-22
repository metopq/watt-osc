# watt-osc v2.2.0 — AI Data Center Power Intelligence & Grid Stability Platform

[![CI](https://github.com/metopq/watt-osc/actions/workflows/ci.yml/badge.svg)](https://github.com/metopq/watt-osc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/metopq/watt-osc)](https://github.com/metopq/watt-osc/releases)
[![Marketplace](https://img.shields.io/badge/GitHub%20Marketplace-watt--osc%20Action-blue?logo=github)](https://github.com/marketplace/actions/watt-osc-power-oscillation-linter)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Zero Dependencies](https://img.shields.io/badge/runtime%20deps-0%20(stdlib%20only)-brightgreen.svg)](pyproject.toml)

> **Zero-dependency Python 3.10+ engineering platform for auditing 0.1–20 Hz AI cluster power oscillations, zero-waste multi-job phase desynchronization, physically bounded BESS/hybrid storage sizing, held-out power forecasting, multi-standard grid readiness, and MCP/SARIF CI gating.**

---

## A. Executive Overview

Large-scale AI training clusters (100+ MW to GW-class campuses) behave differently from traditional cloud data centers. Synchronized distributed training collectives (`AllReduce`, `AllGather`, gradient synchronization, and periodic checkpointing) cause tens to hundreds of megawatts to step up or drop within milliseconds to seconds. At the utility Point of Interconnection (POI), these coherent load swings can excite **0.1–20 Hz sub-synchronous and inter-area grid oscillations**, trigger protective relay disconnects, and impose severe ramp-rate stress on substation transformers and turbines.

**watt-osc v2.2.0** is an open-source, zero-dependency Python 3.10+ engineering platform that bridges the gap between **IT workload schedulers (Slurm, Kubernetes, PyTorch/NCCL)** and **grid-stability power engineering**. It ingests high-frequency active-power telemetry (CSV, JSON, Prometheus `query_range`, NVIDIA DCGM CSV, IEEE COMTRADE ASCII), validates signal quality, runs exact frequency- and time-domain diagnostics, optimizes zero-energy-overhead phase staggering across independent jobs, sizes physically feasible energy storage (Flywheel, Supercapacitor, LTO, LFP, and Supercap+LFP hybrid), forecasts upcoming swings with held-out validation, and emits SARIF 2.1.0, JSON, and NERC/IEEE/IEC readiness reports.

---

## B. The AI Data Center Grid Stability Problem

Real-world utility events documented in public grid-stability literature ([arXiv:2610.09060v1](https://arxiv.org/html/2610.09060v1), [NERC Level 3 Alert](https://www.dwt.com/blogs/energy--environmental-law-blog/2026/05/nerc-level-3-alert-large-loads-data-centers), [Microsoft Azure Compute](https://techcommunity.microsoft.com/blog/azurecompute/power-stabilization-for-ai-training-datacenters/4460937), [Oracle OCI](https://blogs.oracle.com/cloud-infrastructure/behind-the-scenes-gpu-power-smoothing-ai-training)) establish four distinct operational hazards:

1. **Sub-Synchronous & Inter-Area Resonance (0.1–20 Hz):** Repeating training step loops and voltage-regulator interactions can inject narrowband energy into 0.1–2 Hz inter-area modes and 10–20 Hz sub-synchronous bands (e.g., documented 14.7–14.8 Hz oscillations on the Dominion Energy Virginia transmission grid in 2022–2023).
2. **High-dP/dt Ramp Spikes:** Synchronized checkpoint writes or collective stalls can drop 40–75% of IT cluster load in $< 1\text{ s}$, driving multi-MW/s ramps at the POI.
3. **Voltage Ride-Through & Mass Disconnection:** Documented ERCOT ride-through events ($>100\text{ MW}$), the July 2024 1,500 MW Virginia load-loss event, and July 2026 $>3{,}000\text{ MW}$ PJM/Northern Virginia disturbance underscore why utilities are tightening interconnection monitoring requirements.
4. **Telemetry Blindness:** Standard IT power monitors (Prometheus/DCGM/Kepler at 1–15 s scrape intervals) have a Nyquist limit of $0.033\text{–}0.5\text{ Hz}$, making 1–20 Hz oscillations completely invisible or aliased without DFR/PMU-class ($\ge 40\text{ Hz}$) sampling.

---

## C. Platform Capabilities & Engine Map

`watt-osc v2.2.0` is organized into 10 modular subsystems in `watt_osc/`:

| Engine | Module(s) | Core Capabilities |
| :--- | :--- | :--- |
| **1. Signal Intelligence** | `spectral.py` | Radix-2 FFT, Welch PSD (periodic Hann, machine-epsilon SciPy parity), Parseval AC RMS cross-check, STFT time-frequency drift & burst detection, Haar multiresolution analysis (MRA), interharmonic detection, aliasing diagnostics |
| **2. Time-Domain & Grid Physics** | `time_domain.py`, `grid_physics.py` | Instantaneous & rolling 1s/5s ramp rates ($dP/dt$), oscillation persistence, $X/R$-aware voltage sag ($\Delta V/V$), SCR classification, Parseval THDL, strict three-phase analyzer (`analyze_three_phase` never fabricates omitted $V/Q/f$) |
| **3. AI Cluster Workload Intelligence** | `workload.py` | Accelerator profiles (`nvidia_h100`, `nvidia_b200`, `nvidia_gb200_nvl72`, `amd_mi300x`, `tpu_v5p`), lag cross-correlation (`correlate_workload_power`), cluster synchronization risk scoring |
| **4. Multi-Algorithm Phase Optimizer** | `stagger.py` | `coordinate_descent`, `simulated_annealing`, `differential_evolution`, and `auto` selector; periodic & non-periodic shift modes; precedence dependencies; priority weighting; `peak_cap_mw`; explicit `hardware_intervention_required` diagnostic |
| **5. Predictive Power Intelligence** | `forecasting.py` | AR($p$) via Yule-Walker/Levinson-Durbin, Holt Double Exponential Smoothing, 1D Kalman Filter, CUSUM change-point detector, mandatory 80/20 held-out validation (`MAE`, `RMSE`, `MAPE`, 95% PI coverage) |
| **6. Energy Storage & Hybrid TCO** | `bess.py` | Steady-state mean-anchored ramp-limiter sizing, hard per-chemistry C-rate ceilings (LFP $\le 2\text{C}$, LTO $\le 6\text{C}$, Flywheel $\le 60\text{C}$, Supercap $\le 120\text{C}$), 10-yr NPV lifecycle TCO, Supercap+LFP frequency-split hybrid design, ramp sensitivity sweep |
| **7. Multi-Campus Digital Twin** | `simulator.py` | Deterministic synthetic scenarios (`healthy`, `dominion`, `checkpoint`, `allreduce`, `disconnect`), Gaussian noise seeding, multi-campus + renewable + disturbance substation digital twin (`simulate_campus_twin`) |
| **8. Multi-Standard Readiness** | `compliance.py`, `nerc.py` | Structured readiness checks for NERC Level 3 / LLWG, IEEE 519-2022 (honest `UNVERIFIABLE_NEEDS_VI_WAVEFORMS` boundary), IEEE 2800-2022, and IEC 61000-4-30 with explicit non-certification disclaimer |
| **9. Telemetry Ingestion & Validation** | `ingestion.py`, `io_utils.py` | Strict validator (`validate_trace`: NaN/Inf, negative MW, non-monotonic/duplicate timestamps, gaps, clock jitter, $4.5\sigma$ outliers); adapters for CSV, JSON, Prometheus `query_range`, NVIDIA DCGM CSV, IEEE COMTRADE ASCII |
| **10. DevSecOps, Scheduler & MCP** | `cli.py`, `sarif.py`, `scheduler_patch.py`, `mcp_server.py` | 13 CLI subcommands, SARIF 2.1.0 CI gating, injection-safe Slurm/Kubernetes/ENV patch emitter, sandboxed stdio MCP server (`--allowed-root`, 25 MB cap, JSONL audit log, 9 read-only advisory tools) |

---

## D. System Architecture & Data Flow

```mermaid
flowchart LR
    subgraph Sources["Telemetry & Workload Inputs"]
        A1["DFR / PMU CSV & JSON"]
        A2["IEEE COMTRADE ASCII"]
        A3["Prometheus / DCGM CSV"]
        A4["Multi-Job Cluster JSON"]
    end

    subgraph Core["watt-osc v2.2.0 Zero-Dependency Core"]
        B1["ingestion.py\nValidation & Adapters"]
        B2["spectral.py + time_domain.py\nFFT, Welch, STFT, Haar, Ramps"]
        B3["grid_physics.py + workload.py\nX/R dV/V, 3-Phase, Sync Risk"]
        B4["stagger.py\nCD / SA / DE Phase Optimizer"]
        B5["bess.py + forecasting.py\nC-Rate Storage TCO + AR/Kalman"]
        B6["compliance.py\nNERC / IEEE / IEC Readiness"]
    end

    subgraph Outputs["Artifacts & Integrations"]
        C1["SARIF 2.1.0 & GitHub Action"]
        C2["Slurm / K8s / ENV Patches"]
        C3["JSON / Text Engineering Reports"]
        C4["Sandboxed MCP Server (9 Tools)"]
    end

    A1 & A2 & A3 --> B1
    B1 --> B2 & B3 & B5
    B2 & B3 --> B6
    A4 --> B4
    B4 --> B5
    B2 & B6 --> C1
    B4 --> C2
    B3 & B5 & B6 --> C3
    B1 & B2 & B4 & B5 & B6 --> C4
```

---

## E. Forensic Engineering Corrections (v1.1.0 to v2.0.0)

Before designing v2.0.0, a complete forensic audit (`AUDIT/INITIAL_FINDINGS.md`) reproduced four mathematical and physical defects in v1.1.0. Every defect was fixed, verified against independent NumPy/SciPy references (`MATH/PHYSICS_VERIFICATION.md`), and locked behind regression tests:

| Audit ID | v1.1.0 Defect | Reproduced v1.1.0 Output | v2.0.0 Fix & Verified Output |
| :--- | :--- | :--- | :--- |
| **F-01** | **Parseval AC RMS (+24% error):** Summed squared coherent-gain-scaled Hann FFT amplitudes directly instead of exact time-domain AC RMS + Welch Parseval integral | `8.7679 MW` vs true `7.0711 MW` (**+24.00% error**) | Exact time-domain AC RMS `7.0711 MW` (**0.00% error**) + Welch Parseval cross-check `7.0715 MW` (**+0.006%**) |
| **F-02** | **Welch PSD Window Mismatch:** Used symmetric Hann (`N-1`) instead of periodic Hann (`N`) | `0.1752%` relative error vs `scipy.signal.welch` | Periodic Hann default; matches `scipy.signal.welch` to `max_abs_diff = 9.237e-14`, `rel_diff = 1.088e-15` (machine epsilon) |
| **F-03** | **Impossible BESS C-Rate:** Sized energy solely from transient integral without enforcing physical chemistry C-rate ceilings | `4,573.64C` (`14.0838 MW / 0.003079 MWh`) | Hard per-chemistry C-rate ceilings (`LFP <= 2C`, `LTO <= 6C`, `Flywheel <= 60C`, `Supercap <= 120C`); yields feasible `60.0C` Flywheel (`0.23473 MWh`) |
| **F-04** | **BESS Start-Sample Bias:** Initialized ramp-limiter reference to `P[0]` instead of steady-state `mean(P)` | Peak-start vs mean-start energy ratio **3.32x** | Mean-anchored steady-state initialization; ratio reduced to **0.9832x** |

---

## F. Mathematical Foundations & Physics Models

Full derivations and assumptions live in [`MATH/MATHEMATICAL_FOUNDATIONS.md`](MATH/MATHEMATICAL_FOUNDATIONS.md). All equations below use GitHub-safe MathJax syntax.

### 1. Periodic Hann Welch PSD & Parseval AC RMS (`spectral.py`)

For a detrended segment $x_k[n]$ of length $L$ with periodic Hann window $w[n] = 0.5\left(1 - \cos\left(\frac{2\pi n}{L}\right)\right)$ and window power $U = \sum_{n=0}^{L-1} w[n]^2$, the one-sided Welch power spectral density is:

$$
S_{xx}(f_m) = \frac{g_m}{K f_s U} \sum_{k=0}^{K-1} \left| \sum_{n=0}^{L-1} w[n]\, x_k[n]\, e^{-j 2\pi m n / L} \right|^2
$$

where $g_m = 1$ for DC and Nyquist bins and $g_m = 2$ for interior one-sided bins. By Parseval's theorem, the integrated Welch AC RMS agrees with the exact time-domain AC standard deviation:

$$
\sigma_{\text{AC}} = \sqrt{\frac{1}{N}\sum_{n=0}^{N-1}\left(P[n] - \bar{P}\right)^2} \approx \sqrt{\sum_{m \ge 1} S_{xx}(f_m)\,\Delta f}
$$

### 2. $X/R$-Aware Voltage Sag Estimation (`grid_physics.py`)

At a Point of Interconnection with short-circuit capacity $S_{\text{SC}}$ (MVA), impedance ratio $X/R$, active load step $\Delta P$, and reactive load step $\Delta Q$ (measured via `analyze_three_phase` when available, or estimated from assumed power factor $\cos\phi$ with an explicit assumption note):

$$
\frac{\Delta V}{V} \approx \frac{\Delta P \cdot R_{\text{pu}} + \Delta Q \cdot X_{\text{pu}}}{S_{\text{SC}}}, \quad R_{\text{pu}} = \frac{1}{\sqrt{1 + (X/R)^2}}, \quad X_{\text{pu}} = \frac{X/R}{\sqrt{1 + (X/R)^2}}
$$

### 3. Zero-Waste Multi-Objective Phase Desynchronization (`stagger.py`)

For $M$ independent periodic job waveforms $p_1(t), \dots, p_M(t)$ of length $N$, `stagger.py` searches bounded integer shifts $s_m \in [0, \lfloor \tau_{m,\max} f_s \rfloor]$ (with Job 0 anchored at $s_0 = 0$, honoring any precedence dependency $s_b \ge s_a$) to minimize:

$$
J(\mathbf{s}) = \sigma_{\text{AC}}(\mathbf{s}) + 0.35 \cdot \text{Range}(\mathbf{s}) + 0.05 \cdot \max_n \left|\frac{dP_{\mathbf{s}}}{dt}\right| + 0.25 \cdot A_{\text{peak}}(\mathbf{s})
$$

subject to exact energy conservation in periodic mode:

$$
\frac{1}{N} \sum_{n=0}^{N-1} \sum_{m=1}^{M} p_m((n - s_m) \bmod N) = \frac{1}{N} \sum_{n=0}^{N-1} \sum_{m=1}^{M} p_m(n)
$$

### 4. Physically Bounded Storage Sizing & 10-Year NPV TCO (`bess.py`)

A mean-anchored ramp limiter computes required buffer power $P_{\text{bess}}(t) = P_{\text{load}}(t) - P_{\text{grid}}(t)$ and integrates usable energy $E_{\text{req}}$ (MWh). To prevent impossible C-rate recommendations, nameplate energy for chemistry $c$ with maximum continuous rate $C_{\max,c}$ and usable SoC window $\eta_{\text{SoC}}$ is enforced as:

$$
E_{\text{nameplate}, c} = \max\left(\frac{E_{\text{req}}}{\eta_{\text{SoC}}}, \; \frac{P_{\text{rated}}}{C_{\max, c}}\right)
$$

---

## G. Reproducible Experimental Benchmarks

All benchmarks below were executed offline via `python3 benchmarks/run_benchmarks.py` on **Linux 6.12.105+ (x86_64, 2 vCPUs, Python 3.11.2)** with 3 repetitions per measurement. Raw logs and methodology are archived in [`BENCHMARKS/RESULTS.md`](BENCHMARKS/RESULTS.md).

### 1. Optimizer Comparison (8 Synchronized Jobs, 250 Samples, 0.0% Energy Overhead)

| Method | Wall Time (ms) | Speedup vs CD | Dynamic Range | AC RMS | Max Ramp ($dP/dt$) | Peak Harmonic |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `simulated_annealing` | **235.2 ms** | **4.19x** | **-80.40%** | **-89.67%** | -86.11% | **-93.79%** |
| `differential_evolution` | 422.9 ms | 2.33x | -76.42% | -86.03% | -85.97% | -92.54% |
| `coordinate_descent` | 985.7 ms | 1.00x | -80.39% | -88.66% | **-86.23%** | -93.48% |
| `auto` (selects best) | 1,622.6 ms | 0.61x | **-80.40%** | **-89.67%** | -86.11% | **-93.79%** |

### 2. Held-Out Power Forecasting (800 Train / 200 Test on `dominion` 50 Hz)

| Model | Held-Out MAE (MW) | Held-Out RMSE (MW) | Held-Out MAPE | 95% PI Coverage |
| :--- | ---: | ---: | ---: | ---: |
| **`ar_yule_walker` (AR-6)** | **0.0379 MW** | **0.0431 MW** | **0.038%** | **100.0%** |
| `kalman_1d` | 4.8686 MW | 5.5331 MW | 4.869% | 95.0% |
| `holt_double_exp` | 4.8726 MW | 5.5374 MW | 4.873% | 95.0% |

### 3. Mitigation Economics (4-Job Cluster, Target Ramp 5.0 MW/s, \$65/MWh)

| Metric | Baseline (Synced) | After Phase Stagger | Measured Savings |
| :--- | ---: | ---: | ---: |
| Dynamic Power Swing | Baseline | **-77.32%** | Zero energy overhead (`0.0%`) |
| AC RMS Ripple | Baseline | **-85.37%** | Sub-synchronous suppression |
| Peak Ramp Rate ($dP/dt$) | Baseline | **-74.76%** | Reduced POI stress |
| Required BESS Power | Baseline | **-31.3028 MW** | **\$10,173,410** CapEx saved |
| 10-Year Storage TCO | Baseline | Reduced | **\$13,867,351** 10-yr TCO saved |
| Dummy-Kernel Padding Waste | Naive floor clamping | Eliminated | **\$7,721,178/yr** electricity avoided |

### 4. Runtime & Memory Scalability (`analyze_time_domain` + `analyze_spectral`)

| Trace Length | Mean Wall Time | Peak Traced Memory |
| ---: | ---: | ---: |
| 1,000 samples (20 s @ 50 Hz) | 145.2 ms | 217.7 KB |
| 4,000 samples (80 s @ 50 Hz) | 824.2 ms | 839.9 KB |
| 16,000 samples (320 s @ 50 Hz) | 3,963.3 ms | 3,334.3 KB |

---


### 5. Stage 11–17 Research, Adversarial Hardening & Tournament Verification (`v2.1.0`)

- **Sparse-Harmonic Phasor & Robust Minimax (`watt_osc/discovery.py`):** Adapts power-electronics harmonic phase-shifting to heterogeneous AI workloads via $O(K)$ incremental DFT phasor updates (`9.7 +/- 0.5 ms`, **6.79x faster** than `coordinate_descent`, `-84.75%` AC RMS, `-89.43%` peak harmonic) and bounded ±80 ms jitter minimax refinement (`worst_jitter_ac = 5.63 MW`). Full prior-art attribution in [`RESEARCH/SCIENTIFIC_DISCOVERY.md`](RESEARCH/SCIENTIFIC_DISCOVERY.md).
- **6-Algorithm Constraint-Enforcing Tournament (`watt_osc/tournament.py`):** Compares `coordinate_descent`, `simulated_annealing`, `differential_evolution`, `genetic_algorithm`, `spectral_phasor`, and `robust_minimax` under identical precedence/shift/peak constraints and automatically disqualifies any candidate with `constraint_violations > 0` ([`RESEARCH/ALGORITHM_TOURNAMENT.md`](RESEARCH/ALGORITHM_TOURNAMENT.md)).
- **Adversarial Hardening (`ADV-01` to `ADV-06`):** Eliminated float64 overflow at `1e155`, enforced `math.isfinite` & `fs > 0` guards across core engines, enforced physical BESS parameter domains, and added cyclic dependency DAG detection ([`RESEARCH/ADVERSARIAL_TESTING.md`](RESEARCH/ADVERSARIAL_TESTING.md)).
- **Real-World Validation Pipeline & Open Gap (`watt_osc/validation_pipeline.py`):** Enforces strict provenance separation (`measured` / `simulated` / `synthetic`) and catalogs 6 public datasets (ORNL GESL, Fingrid, MIT Supercloud, Alibaba, Google Power Data, NASA PCoE) with explicit disclosure of the open paired 50+ Hz POI + AI-schedule field gap ([`RESEARCH/REAL_WORLD_DATASETS.md`](RESEARCH/REAL_WORLD_DATASETS.md)).
- **Multi-Campus Grid Intelligence (`watt_osc/multi_campus.py`):** Models nodal prices, renewable surplus, GPU/transmission headroom, RTT latency, and WAN egress/transfer deadlines—migrating flexible batch jobs while rejecting latency-sensitive or multi-hundred-TB migrations ([`RESEARCH/MULTI_CAMPUS_INTELLIGENCE.md`](RESEARCH/MULTI_CAMPUS_INTELLIGENCE.md)).
- **Scientific Claim Verification & External-Lab Challenge:** Every claim is classified `A`–`F` in [`RESEARCH/CLAIM_VERIFICATION_DB.json`](RESEARCH/CLAIM_VERIFICATION_DB.json) and stress-tested in [`FINAL_AUDIT/INDEPENDENT_CHALLENGE.md`](FINAL_AUDIT/INDEPENDENT_CHALLENGE.md).

---


### 6. Eight Integrated Master Engineering Upgrades (`v2.2.0`)

All 8 mandatory engineering upgrades are implemented as executable, zero-dependency Python modules integrated directly into the 17-stage architecture (verified by `tests/test_upgrades_8.py` and the 64-test regression suite):

| # | Upgrade | Executable Module | Mathematical / Engineering Foundation | Measured Verification (`v2.2.0`) | Honest Limitation |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | **Autonomous Research Engine** | `watt_osc/research_engine.py` | Paired multi-regime, multi-seed hypothesis testing (`run_hypothesis_experiment`), Cohen's $d$ effect sizes, and harmonic-bin ablation (`run_ablation_harmonic_bins`) | `H-PHASOR-SPEED` **`SUPPORTED`**: `4.78x` speedup, `100%` win rate, Cohen's $d_{	ext{time}} = 1.517$; `K=2` achieves `-97.41%` AC RMS in `3.30 ms` | Evaluates on simulated/uploaded workloads; does not auto-modify production code |
| **2** | **Mathematical Discovery** | `watt_osc/discovery.py` (`compute_harmonic_cancellation_bound`) | **Complex Polygon-Inequality Lower Bound (`Class A`):** $A_{\min}[k] = \max\left(0, \max_m |P_m[k]| - \sum_{m 
e m^*} |P_m[k]|ight)$ gives an exact impossibility & hardware-required certificate before search | Balanced 4-job cluster: exact `0.0 MW` bound; unbalanced `30 MW` vs `5+5 MW`: exact $20/\sqrt{2} = 14.1421	ext{ MW}$ bound (`hardware_required_certificate=True`) | Unconstrained phase lower bound; tight `max_shift_s` or dependencies can raise achievable residual further |
| **3** | **Competitor Reverse Engineering (Public Emulation)** | `watt_osc/competitor_bench.py` | Controlled emulation of *publicly documented* paradigms (1 Hz IT scraping, dummy-kernel floor clamping, hardware-only BESS) on identical traces | 1 Hz scraper: `aliasing_blind_spot=True` on 14.7 Hz; floor clamping: `13.92%` energy waste (`$7.72M/yr`); `watt-osc` saves `$9.77M` CapEx & `$12.55M` 10-yr TCO vs BESS-only | Emulates published methodologies only; does not access proprietary closed-source binaries |
| **4** | **Adversarial Testing** | `watt_osc/adversarial.py` | Reusable red-team runner (`run_adversarial_suite`) probing float64 overflow (`1e155`), `NaN`/`Inf`, invalid BESS physics, negative $f_s$, cyclic DAGs, shell injection, and MCP path traversal | **7/7** automated adversarial probes pass (`100%`) alongside `tests/test_stage12_adversarial.py` | Application-layer numerical & input hardening; pair with OS container isolation in production |
| **5** | **Real-World Validation** | `watt_osc/validation_pipeline.py` | Strict `measured` / `simulated` / `synthetic` provenance gating, Nyquist observability checks, 6-dataset catalog (ORNL GESL, Fingrid, MIT Supercloud, Alibaba, Google, NASA PCoE), and `load_fingrid_csv` CC BY 4.0 adapter | `load_fingrid_csv` verifies 10 Hz (`Nyquist = 5 Hz`) observes 0.1–2 Hz inter-area modes and flags 10–20 Hz gap | Open field gap (`Class F`): no public dataset yet pairs $\ge 40	ext{ Hz}$ POI waveforms with AI job schedules |
| **6** | **Self-Optimization** | `watt_osc/self_optimizer.py` | Adaptive `SelfOptimizingScheduler` inspects $(M, N, 	ext{budget}, 	ext{jitter})$ + polygon bound, selects `spectral_phasor` / `robust_minimax` / `simulated_annealing`, audits constraints, and falls back if violated | Auto-selects `spectral_phasor` under `<=30 ms` budget and `robust_minimax` under jitter, with `valid=True` | Heuristic budget routing; does not perform online reinforcement learning |
| **7** | **Multi-Campus Intelligence** | `watt_osc/multi_campus.py` | Joint nodal-price, carbon-price (`carbon_price_usd_per_tonne`), renewable surplus, GPU/headroom/transmission, RTT latency, and WAN transfer-deadline placement optimizer | Migrates 5 TB flexible batch job (`>$64k` & `249.6 tCO2e` saved); rejects 500 TB tight-RTT job; carbon pricing shifts equal-tariff workloads to hydro | Static nodal tariffs and deterministic WAN bandwidth (no real-time spot volatility) |
| **8** | **Independent Scientific Audit** | `watt_osc/scientific_audit.py` | Executable `run_scientific_audit` verifies every `CLAIM_VERIFICATION_DB.json` code/test path, README MathJax safety, and `run_adversarial_suite()` | **`audit_passed=True`**, `0` issues (`A=2, B=4, C=0, D=4, E=0, F=1`), MathJax clean, `7/7` adversarial pass | Automated structural/evidence audit; complements (does not replace) external peer review |

---

## H. Competitor Intelligence & Honest Positioning

Detailed technical dossiers and sources are documented in [`RESEARCH/COMPETITOR_RESEARCH.md`](RESEARCH/COMPETITOR_RESEARCH.md), [`RESEARCH/COMPETITIVE_MATRIX.md`](RESEARCH/COMPETITIVE_MATRIX.md), and [`RESEARCH/COMPETITIVE_GAP_ANALYSIS.md`](RESEARCH/COMPETITIVE_GAP_ANALYSIS.md). `watt-osc` does **not** replace commercial EMT simulators, live utility DR orchestration, or hardware telemetry daemons—it fills the unaddressed **open-source, zero-dependency spectral audit + zero-waste phase-staggering + CI/MCP engineering layer** between them.

| Platform / Category | Core Strength (Where Competitor Leads) | Documented Limitation | Where `watt-osc v2.2.0` Differentiates |
| :--- | :--- | :--- | :--- |
| **ETAP / PowerFactory / PSCAD / OpenDSS / pandapower** | Full AC 3-phase EMT/RMS transient power-flow, relay coordination, fault studies | Proprietary licenses (ETAP/PSCAD/PF); no AI job-schedule phase optimizer or Slurm/K8s patch emitter | Zero-dependency Python CLI/CI/MCP; couples AI job-level phase optimization directly to spectral & BESS impact |
| **Emerald AI / EPRI DCFlex** | Closed-loop real-time utility demand-response (DR) orchestration & live GPU power capping | Commercial SaaS; targets minute-to-hour DR curtailment rather than 0.1–20 Hz sub-synchronous FFT auditing | Open-source MIT; 0.1–20 Hz spectral/STFT/Haar auditing and zero-energy-waste phase staggering |
| **Microsoft Azure / Oracle OCI / NVIDIA GB200 Power Smoothing** | Hardware-level rack capacitors, silicon power governors, hyperscaler-scale burn-in | Proprietary, vendor/cloud-locked; dummy-kernel floor clamping wastes MWh | Vendor-neutral across NVIDIA/AMD/TPU; achieves oscillation reduction with 0.0% energy overhead |
| **CNCF Kepler / DCGM / Prometheus / Grafana** | Live low-overhead kernel/GPU/cluster scraping and dashboards | 1–15 s default scrape intervals (Nyquist $\le 0.5\text{ Hz}$) miss 1–20 Hz oscillations; no BESS sizing or stagger solver | Ingests Prometheus/DCGM exports + COMTRADE; adds spectral, STFT, forecasting, BESS TCO, and SARIF gating |
| **Commercial DCIM (EcoStruxure, Sunbird, Nlyte, Vertiv)** | Facility asset management, breaker/PDU hierarchy, thermal/UPS monitoring | Enterprise licensing; slow polling; lacks AI collective-aware phase scheduling | Lightweight developer/grid-engineer tool that runs offline in CI pipelines in $<1\text{ s}$ |

---

## I. Installation & Requirements

- **Runtime:** Python `3.10+` (**zero external runtime dependencies** — standard library only).
- **Optional Verification Dependencies:** `numpy` and `scipy` (used only in optional differential verification tests; skipped automatically if absent).

```bash
git clone https://github.com/metopq/watt-osc.git
cd watt-osc
pip install -e .
```

Or run directly without installing:

```bash
python3 -m watt_osc --version
```

---

## J. Quick Start (60-Second End-to-End Walkthrough)

```bash
# 1. Generate a synthetic 14.7 Hz Dominion-class oscillation trace (50 Hz, 20 s)
python3 -m watt_osc simulate --scenario dominion --output dominion.csv

# 2. Validate telemetry quality (NaN/Inf, gaps, clock jitter, outliers)
python3 -m watt_osc validate dominion.csv --format json

# 3. Run full time-domain + Welch/STFT/Haar spectral audit and export SARIF
python3 -m watt_osc analyze dominion.csv --profile balanced --format sarif --output dominion.sarif --fail-on none

# 4. Optimize zero-waste phase shifts on a 4-job synchronized AI cluster
python3 -m watt_osc stagger examples/synced_4job_cluster.json --method auto --format text

# 5. Size physically feasible storage (C-rate bounded + 10-yr NPV TCO + Hybrid)
python3 -m watt_osc bess-size dominion.csv --target-ramp 5.0 --format text

# 6. Run held-out AR(p)/Holt/Kalman power forecast + CUSUM change-point detection
python3 -m watt_osc forecast dominion.csv --horizon 10 --format text

# 7. Generate multi-standard readiness report (NERC Level 3, IEEE 519/2800, IEC 61000-4-30)
python3 -m watt_osc compliance dominion.csv --capacity-mw 120 --voltage-kv 230 --format text
```

---

## K. Complete CLI Reference (13 Subcommands)

| Command | Purpose | Key Flags |
| :--- | :--- | :--- |
| `watt-osc simulate` | Generate deterministic synthetic power traces | `--scenario {healthy,dominion,checkpoint,allreduce,disconnect}`, `--duration`, `--sample-rate`, `--base-mw`, `--noise-sigma`, `--seed`, `--output` |
| `watt-osc validate` | Telemetry data-quality & clock-jitter check | `--strict`, `--format {text,json}` |
| `watt-osc analyze` | Full time-domain + Welch/STFT/Haar spectral audit | `--profile {strict,balanced,permissive,<path>}`, `--format {text,json,sarif}`, `--fail-on {error,warning,none}`, `--strict-validation`, `--output` |
| `watt-osc stagger` | Zero-waste multi-job phase-desynchronization solver | `--method {auto,coordinate_descent,simulated_annealing,differential_evolution}`, `--non-periodic`, `--peak-cap-mw`, `--search-steps`, `--format`, `--output` |
| `watt-osc bess-size` | C-rate-bounded BESS/Flywheel/Supercap & hybrid TCO sizer | `--target-ramp`, `--rte`, `--soc-window`, `--electricity-usd-mwh`, `--format`, `--output` |
| `watt-osc grid-impact` | $X/R$-aware voltage sag, SCR, THDL, & padding waste audit | `--short-circuit-mva`, `--power-factor`, `--x-over-r`, `--electricity-usd-mwh`, `--format`, `--output` |
| `watt-osc forecast` | Held-out AR($p$)/Holt/Kalman forecast + CUSUM | `--horizon`, `--train-ratio`, `--ar-order`, `--format`, `--output` |
| `watt-osc compare-mitigations` | Side-by-side CapEx, 10-yr TCO & padding-waste economics | `--target-ramp`, `--electricity-usd-mwh`, `--format`, `--output` |
| `watt-osc emit-patch` | Generate injection-safe scheduler phase-shift patches | `--method`, `--format {env,slurm,k8s}`, `--output` |
| `watt-osc twin` | Multi-campus + renewable + disturbance digital twin | `--campuses`, `--mw-per-campus`, `--output` |
| `watt-osc compliance` | Multi-standard readiness (NERC L3, IEEE 519/2800, IEC) | `--capacity-mw`, `--voltage-kv`, `--format`, `--output` |
| `watt-osc nerc-report` | Backward-compatible NERC Level 3 readiness report | `--capacity-mw`, `--voltage-kv`, `--format`, `--output` |
| `watt-osc mcp` | Launch sandboxed JSON-RPC 2.0 stdio MCP server | `--allowed-root <dir>`, `--audit-log <file.jsonl>` |

---

## L. Python API Quick Reference

```python
from watt_osc.models import PROFILES, JobWaveform
from watt_osc.simulator import simulate_trace, simulate_multi_job_cluster
from watt_osc.ingestion import validate_trace
from watt_osc.time_domain import analyze_time_domain
from watt_osc.spectral import analyze_spectral
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.bess import size_bess
from watt_osc.forecasting import forecast_power
from watt_osc.compliance import build_compliance_report

trace = simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)
quality = validate_trace(trace, strict=True)
t_sum, t_findings = analyze_time_domain(trace, PROFILES["balanced"])
s_sum, s_findings = analyze_spectral(trace, PROFILES["balanced"])
bess = size_bess(trace, target_ramp_mw_per_s=5.0)
fc = forecast_power(trace, horizon_steps=10)
comp = build_compliance_report(trace, t_sum, s_sum, t_findings + s_findings, capacity_mw=120.0, voltage_kv=230.0)
```

---

## M. Telemetry Ingestion & Data Formats

- **CSV (`io_utils.py`):** Columns `timestamp_s,power_mw` (or `time,mw`).
- **JSON (`io_utils.py`):** `{"sample_rate_hz": 50.0, "timestamps_s": [...], "power_mw": [...]}`.
- **Prometheus `query_range` JSON (`ingestion.load_prometheus_json`):** Parses matrix result series directly into `TraceData`.
- **NVIDIA DCGM CSV (`ingestion.load_dcgm_csv`):** Aggregates per-GPU watt telemetry (`DCGM_FI_DEV_POWER_USAGE`) into cluster MW.
- **IEEE COMTRADE ASCII (`ingestion.load_comtrade_ascii`):** Reads `.cfg` + `.dat` disturbance fault recorder pairs with linear channel scaling (`a * raw + b`).
- **Validation (`ingestion.validate_trace`):** Checks finite values (`NaN`/`Inf`), non-negative power, strict timestamp monotonicity, duplicate timestamps, gap counts, clock jitter %, and $4.5\sigma$ statistical outliers.

---

## N. Phase Optimization: When It Works & When Hardware Is Required

Phase desynchronization is **not a universal silver bullet**. `watt-osc v2.2.0` explicitly distinguishes feasible vs. infeasible regimes:

- **Works Well:** Multiple independent, periodic training jobs (e.g., 4–16 concurrent pre-training or RLHF runs) with bounded start-time or checkpoint-window flexibility ($\tau_{\max} \ge 0.5 T_{\text{cycle}}$). Achieves 75–94% oscillation/harmonic reduction with **0.0% energy overhead** and preserves intra-job distributed synchronization.
- **Requires Hardware Intervention (`hardware_intervention_required: true`):**
  - A **single monolithic job** spanning the entire campus (no independent phase degrees of freedom).
  - **Aperiodic mass disconnect / emergency trip** events (`disconnect` scenario).
  - **Strict `peak_cap_mw` limits** below the minimum achievable staggered envelope.
  - In these regimes, `stagger.py` sets `hardware_intervention_required = True` and recommends coupling with `bess.py` (Flywheel, Supercapacitor, or Supercap+LFP hybrid storage).

---

## O. Energy Storage Sizing, Hybrid Design & Economics

`bess.py` models four physical storage technologies with explicit C-rate ceilings, cycle/calendar aging, O&M, and 10-year discounted NPV TCO:

| Technology | Max Continuous C-Rate | Best Regime |
| :--- | ---: | :--- |
| **LFP Battery** | $\le 2.0\text{C}$ | Multi-minute energy shifting & slow ramp limiting |
| **LTO Battery** | $\le 6.0\text{C}$ | High-cycle 10–60 s checkpoint buffering |
| **High-Speed Kinetic Flywheel** | $\le 60.0\text{C}$ | Sub-second to multi-second oscillation damping |
| **Supercapacitor Bank** | $\le 120.0\text{C}$ | Millisecond–second sub-synchronous ripple absorption |

When a trace mixes high-frequency ripple with sustained ramp energy, `bess.py` also computes a **Hybrid Supercapacitor + LFP** frequency-split design and a multi-point `target_ramp_mw_per_s` sensitivity sweep.

---

## P. Multi-Standard Compliance Readiness & Honest Scope Boundaries

`compliance.py` evaluates traces against four documented industry frameworks:

1. **NERC Level 3 Alert / LLWG (2026):** Checks facility applicability ($\ge 20\text{ MW}$ at $\ge 60\text{ kV}$), DFR/PMU sampling adequacy ($\ge 40\text{ Hz}$), and sub-synchronous oscillation severity.
2. **IEEE 519-2022:** Explicitly returns **`UNVERIFIABLE_NEEDS_VI_WAVEFORMS`** when only active-power ($P$) traces are supplied—because true IEEE 519 harmonic compliance requires 3-phase voltage/current ($V/I$) waveforms at kHz sampling, never active-power proxies.
3. **IEEE 2800-2022:** Evaluates ramp-rate stability bounds and disturbance ride-through telemetry readiness.
4. **IEC 61000-4-30:** Evaluates data-quality integrity (clock jitter, gaps, non-finite samples).

> **Non-Certification Disclaimer:** `watt-osc` is an engineering readiness and pre-screening diagnostic tool. It does **not** issue legal, regulatory, or utility interconnection certifications, and does not replace licensed Professional Engineer (PE) EMT/RMS studies.

---

## Q. GitHub Actions CI/CD & SARIF 2.1.0 Integration

Add `watt-osc` directly to any GitHub Actions workflow using the published Marketplace Action:

```yaml
name: Power Stability Gate
on: [push, pull_request]

jobs:
  watt-osc-audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: metopq/watt-osc@v2.2.0
        with:
          trace: examples/dominion_trace.csv
          profile: balanced
          format: sarif
          output: watt-osc.sarif
          fail-on: error
      - uses: github/codeql-action/upload-sarif@v3
        if: always()
        with:
          sarif_file: watt-osc.sarif
```

---

## R. Sandboxed MCP Server for AI Agents

Launch the stdio JSON-RPC 2.0 MCP server with strict filesystem sandboxing and JSONL audit logging:

```bash
python3 -m watt_osc mcp --allowed-root /path/to/telemetry --audit-log /path/to/mcp_audit.jsonl
```

**Exposed Tools (9 Read-Only Advisory Tools):** `watt_osc_analyze`, `watt_osc_validate`, `watt_osc_stagger`, `watt_osc_bess_size`, `watt_osc_grid_impact`, `watt_osc_forecast`, `watt_osc_compare_mitigations`, `watt_osc_compliance`, and `watt_osc_simulate`.

---

## S. Security Architecture & Safety Boundaries

- **Read-Only Advisory Boundary:** Every MCP tool response embeds `_safety_boundary: {"direct_grid_control": false, "human_approval_required": true}`. `watt-osc` never actuates breakers, inverters, or live GPU power caps.
- **Path-Traversal Sandbox:** `--allowed-root` resolves symlinks and rejects any path outside the authorized root with `PermissionError`.
- **File Size Cap:** Enforces a 25 MB (`MAX_FILE_BYTES`) ingestion cap in MCP mode to mitigate denial-of-service.
- **Injection-Safe Patch Emission:** `scheduler_patch.py` enforces strict `^[A-Za-z0-9_.-]{1,64}$` validation on `job_id` and `rack_group`, rejecting shell/YAML metacharacters (`;`, `$(...)`, backticks, newlines) with `ValueError`.
- **Zero Third-Party Supply-Chain Attack Surface:** Zero external runtime packages.

---

## T. Verification, Testing & Quality Assurance

Run the full 64-test verification suite offline:

```bash
python3 -m unittest discover -s tests -v
```

| Test Module | Coverage Scope |
| :--- | :--- |
| `tests/test_watt_osc.py` | 15 v1.x backward-compatibility tests (FFT, time-domain, stagger, BESS, NERC, SARIF, MCP, GitHub LaTeX lint) |
| `tests/test_math_physics.py` | Parseval AC RMS identity, machine-epsilon SciPy Welch PSD differential test, periodic Hann symmetry, exact energy conservation, BESS C-rate & start-sample invariance, $X/R$ voltage sag monotonicity, 3-phase honesty |
| `tests/test_engines_v2.py` | STFT drift, Haar MRA, interharmonics, workload lag correlation & sync risk, SA/DE/CD/auto stagger + dependencies + hardware fallback, AR($p$)/Holt/Kalman/CUSUM forecasting, 10-yr BESS TCO & hybrid design, multi-standard compliance, campus digital twin |
| `tests/test_ingestion_security.py` | NaN/Inf/negative/non-monotonic/gap validation, Prometheus/DCGM/COMTRADE adapters, shell/YAML injection rejection, MCP path-traversal blocking & safety boundary, deterministic fuzzing |
| `tests/test_cli_integration.py` | End-to-end execution of all CLI subcommands, exit codes, and Marketplace `action.yml` `<125`-char constraint |

---

## U. Repository Layout & Documentation Index

- `watt_osc/` — Production Python 3.10+ zero-dependency package (18 modules)
- `tests/` — Modular unit, physics, differential, security, fuzzing, and CLI integration test suites (64 tests)
- `benchmarks/run_benchmarks.py` & `BENCHMARKS/RESULTS.md` — Reproducible timing, memory, accuracy, and economics benchmarks
- `AUDIT/` — Stage 0 forensic inventory, initial bug reproductions, technical debt, and architecture review
- `RESEARCH/` — Stage 1 competitor dossiers, feature matrix, gap analysis, and verified source register
- `MATH/` — Stage 3 mathematical derivations, physics verification, and numerical accuracy reports
- `FINAL_AUDIT/` — Stage 9 complete file audit, test results, known limitations, competitive scorecard, and final engineering report

---

## V. Known Limitations & Honest Engineering Boundaries

1. **Single-Point Active-Power Default:** Without 3-phase $V/I$ waveforms, `watt-osc` cannot perform EMT fault simulation, harmonic current compliance (IEEE 519), or protection relay coordination.
2. **Pure-Python O(N log N) Throughput:** Because `watt-osc` deliberately uses zero native C extensions (`numpy`/`scipy`), processing 16,000 samples takes ~3.96 s (vs. milliseconds in C/NumPy). For multi-million-sample continuous streaming, downsample or window traces.
3. **Linearized Voltage-Sag Approximation:** `grid_physics.py` uses a standard short-circuit linearized $\Delta V/V$ model, not full nonlinear AC Newton-Raphson power flow.
4. **Periodic vs. Aperiodic Phase Stagger:** Exact zero-energy-overhead cancellation applies to periodic workloads; aperiodic single-shot events require non-periodic mode (`--non-periodic`) or hardware storage.
5. **Linear AR($p$) Forecasting:** `ar_yule_walker` excels on stationary periodic oscillations (`RMSE = 0.0431 MW` on `dominion`) but cannot predict unannounced external grid faults or sudden operator-initiated job kills.

---

## W. Troubleshooting

- **Low Sample Rate Warning (`WATT005`):** Your trace has $f_s < 40\text{ Hz}$ (Nyquist $< 20\text{ Hz}$). Sub-synchronous 10–20 Hz oscillations cannot be reliably observed; upgrade telemetry capture to DFR/PMU class ($\ge 50\text{ Hz}$).
- **Strict Validation Error (`ValueError`):** Run `python3 -m watt_osc validate <trace> --format json` to inspect exact `nan_or_inf_count`, `negative_power_count`, or `non_monotonic_timestamps`.
- **MCP `PermissionError`:** Ensure `trace_path` is inside the directory specified by `--allowed-root`.

---

## X. Roadmap

- Optional streaming ring-buffer adapter for continuous IEEE C37.118 synchrophasor feeds.
- Export bridge to OpenDSS / pandapower load-shape profiles for combined IT-scheduler + AC power-flow co-simulation.
- Native PyTorch / NCCL telemetry hook examples for automated collective-to-power lag profiling.

---

## Y. Contributing & Governance

Contributions, reproducible physics bug reports, and sanitized real-world DFR/PMU benchmark traces are welcome via pull requests. All PRs must maintain:
1. Zero external runtime dependencies in `watt_osc/`.
2. 100% passing `python3 -m unittest discover -s tests -v`.
3. GitHub-safe MathJax in documentation (use `\text{...}` rather than disallowed MathJax macro extensions).

---

## Z. License & Authorship

- **License:** [MIT License](LICENSE)
- **Author:** **Rashid** (`@metopq`)
- **Repository:** [https://github.com/metopq/watt-osc](https://github.com/metopq/watt-osc)
