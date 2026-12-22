# Stage 17 — Independent External-Lab Challenge (Adversarial Critique of watt-osc v2.1.0)

> **Perspective:** Independent external power-systems & AI-infrastructure research laboratory attempting to *disprove* and stress-test `watt-osc`'s claims, models, and architecture.

## 1. Where the Mathematical Models Are Approximate or Fail
- **Linearized Voltage Sag (`grid_physics.py`):** $\Delta V / V \approx (\Delta P R_{\text{pu}} + \Delta Q X_{\text{pu}}) / S_{\text{SC}}$ is a first-order small-signal approximation. Under weak-grid conditions ($\text{SCR} < 3$), inverter-based resource (IBR) phase-locked-loop (PLL) instability, transformer saturation, and nonlinear reactive-power limits invalidate linear $\Delta V / V$.
- **Active-Power-Only Harmonic Proxy:** Active-power FFT ($P(t)$) detects *power-envelope oscillations* (0.1–20 Hz), NOT 60 Hz voltage/current harmonic distortion (5th, 7th, 11th harmonics at 300–660 Hz). `compliance.py` correctly refuses to certify IEEE 519-2022, which is honest—but confirms `watt-osc` cannot replace power-quality analyzers.
- **Stationary AR($p$) Forecasting (`forecasting.py`):** `0.0431 MW` RMSE on synthetic `dominion` looks impressive only because `dominion` is a clean stationary sinusoid. On real stochastic inference bursts or sudden NCCL straggler stalls, linear AR($p$) accuracy will degrade sharply.

## 2. Where Phase Optimization Creates Hidden Costs or Fails
- **Cluster Fragmentation & Queue Delay:** Shifting job start times by `max_shift_s` (e.g., 2–5 s) is trivial for periodic loops, but real multi-tenant clusters have asynchronous arrivals, elastic auto-scaling, and preemption that continuously perturb phase alignment.
- **Zero-Energy-Overhead Caveat:** Exact `0.0%` overhead holds only in periodic steady state. In finite-horizon non-periodic runs, shifting jobs extends total wall-clock makespan slightly, increasing idle base-load (cooling/network) energy.
- **Monolithic Single-Job Blind Spot:** If a single 100,000-GPU frontier training run occupies 100% of a campus, there are zero independent jobs to stagger—hardware storage or workload-internal power shaping is mandatory.

## 3. Where Benchmarks Could Mislead If Misread
- **Synthetic Economic Headlines (\$10.17M CapEx / \$13.87M TCO Saved):** These figures are exact mathematical outputs of the 4-job synthetic benchmark (`synced_4job_cluster.json`), NOT field-measured utility savings. Real savings depend heavily on actual synchronization fraction, utility tariff ramp penalties, and local BESS EPC pricing.
- **No Paired Real-World Field Validation (`CLM-10`):** Until tested on real $\ge 50\text{ Hz}$ substation DFR COMTRADE captures paired with production Slurm/Kubernetes GPU schedules, all economic and mitigation percentages remain **`Class D` (Simulation-Supported)**.

## 4. Where the Architecture Cannot Scale
- **Pure-Python Single-Thread Ceiling:** Zero runtime dependencies is a deployment superpower for CI/MCP, but pure-Python FFT/Welch takes `~3.96 s` on 16,000 samples. It cannot ingest real-time 10 kHz multi-substation Point-on-Wave streams without a C/Rust/NumPy front-end or windowing pre-aggregator.
- **Large-$M$ Phase Search:** For `M = 1,000+` jobs, full time-domain SA/CD slows down linearly in $M \cdot N$; `spectral_phasor` mitigates this via $O(K)$ incremental updates, but initial DFT projection still scales as $O(M \cdot K \cdot N)$.

## 5. Where Competitors Remain Decisively Superior
- **ETAP / DIgSILENT PowerFactory / PSCAD / OpenDSS / pandapower:** Decisively superior for 3-phase EMT transients, nonlinear AC load flow, short-circuit fault studies, and relay coordination.
- **Emerald AI / EPRI DCFlex:** Decisively superior for live closed-loop utility demand-response actuation.
- **Kepler / NVIDIA DCGM / Prometheus:** Decisively superior for real-time low-overhead hardware/kernel telemetry collection.
- **Commercial DCIM (EcoStruxure, Vertiv, Sunbird):** Decisively superior for physical breaker/PDU hierarchy and thermal/cooling operations.
