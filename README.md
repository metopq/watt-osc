<p align="center">
  <img src="assets/watt-osc-social-preview.png" alt="WATT-OSC — AI Data Center Power Intelligence and Grid Stability Platform" width="100%">
</p>

# WATT-OSC — AI Data Center Power Intelligence & Grid Stability Platform

[![CI](https://github.com/metopq/watt-osc/actions/workflows/ci.yml/badge.svg)](https://github.com/metopq/watt-osc/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/metopq/watt-osc?include_prereleases&sort=semver)](https://github.com/metopq/watt-osc/releases)
[![GitHub Marketplace](https://img.shields.io/badge/GitHub%20Marketplace-watt--osc%20Action-blue?logo=github)](https://github.com/marketplace/actions/watt-osc-power-oscillation-linter)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)

**Version:** `2.3.0` | **Runtime Dependencies:** Zero (Python 3.10+ stdlib only) | **Verified Tests:** `78/78` passing | **CLI Commands:** `16` | **MCP Tools:** `12` | **Author:** Rashid (`@metopq`)

---

## A. Executive Summary

**WATT-OSC** is an open-source, zero-dependency, offline-verifiable Python engineering platform for auditing, modeling, and mitigating sub-second to multi-minute power oscillations (`0.01–20 Hz`) in AI data centers. It combines high-resolution spectral signal intelligence, reduced-order grid-impact screening, constrained multi-job **workload phase desynchronization**, physically constrained single- and hybrid-chemistry BESS sizing, multi-standard interconnection readiness packets, and a sandboxed Model Context Protocol (MCP) server for AI-assisted workflows.

Every mathematical claim in this repository is tracked in `RESEARCH/CLAIM_VERIFICATION_DB.json` and continuously verified by `python3 -m watt_osc audit` (currently **2 Class A Mathematically Proven**, **4 Class B Numerically Verified**, **4 Class D Simulation-Supported**, **0 Class C Live-Hardware Claimed**, and **1 Class F Open Field-Validation Gap**).

### 30-Second Quick Start

```bash
git clone https://github.com/metopq/watt-osc.git && cd watt-osc
python3 -m watt_osc sync-risk examples/synced_4job_cluster.json
python3 -m watt_osc stagger examples/synced_4job_cluster.json --method auto
python3 -m watt_osc audit
```

![WATT-OSC Simulated 4-Job Cluster Before vs After Phase Desynchronization](assets/watt-osc-demo-waveform.png)

*Simulated demonstration (`examples/synced_4job_cluster.json`): time-domain AC RMS reduction and FFT harmonic suppression computed directly by `watt_osc`.*

---

## B. AI Data Center Power Problems

Large-scale synchronous AI training clusters (AllReduce collectives, barrier syncs, and checkpoint saves) create periodic and impulsive megawatt load swings that conventional enterprise IT facilities never produced:

1. **Sub-Synchronous & Electromechanical Oscillations (`0.1–20 Hz`):** Synchronized GPU training steps can excite inter-area (`0.1–1.0 Hz`), local-plant (`1.0–5.0 Hz`), and sub-synchronous control interaction (`5.0–20.0 Hz`, including Dominion-class `14.7–14.8 Hz` modes).
2. **Severe Ramp Rates ($dP/dt$):** Simultaneous checkpointing or job aborts produce multi-tens-of-MW/s ramps that stress substation voltage regulators and turbine governors.
3. **IT Telemetry Aliasing Blind Spot:** Standard IT scrapers (`1 Hz`, Nyquist $f_N = 0.5\text{ Hz}$) are mathematically blind to `1–20 Hz` grid oscillation modes and alias high-frequency energy into false low-frequency readings.
4. **Hardware-Only Over-Sizing & Dummy-Load Waste:** Sizing batteries alone for fast high-C-rate pulses forces expensive power-limited installations, while dummy-kernel floor clamping burns substantial unproductive electricity.

---

## C. WATT-OSC Technical Differentiation

- **Software-First Phase Desynchronization (`stagger.py`, `discovery.py`):** Staggers independent training jobs in phase to cancel coherent harmonics before sizing residual storage. Under periodic circular shifting, energy conservation is an exact mathematical identity (**Class A**). Under causal finite-horizon shifting (`periodic=False`), `stagger.py` explicitly accounts for pre-launch idle energy (`idle_padding_energy_mwh`) and deferred tail energy (`tail_deferred_energy_mwh`) instead of claiming zero overhead.
- **Exact Analytical Cancellation Lower Bound (`compute_harmonic_cancellation_bound`, `CLM-11`):** Proves via the complex polygon/triangle inequality *before running any iterative solver* whether software staggering can cancel a given harmonic or whether physical storage is mathematically unavoidable (`hardware_required_certificate`).
- **Physically Valid BESS & Hybrid Storage (`bess.py`):** Enforces hard per-chemistry C-rate ceilings (`LFP <= 2C`, `LTO <= 6C`, `Flywheel <= 60C`, `Supercapacitor <= 120C`), anchors residuals at steady-state $\bar{P}$ (eliminating start-sample bias), and models 10-year NPV lifecycle TCO with hybrid Supercapacitor + LFP frequency splitting.
- **Executable Scientific Audit (`scientific_audit.py`):** Ships with a runnable self-audit (`watt-osc audit`) verifying all 11 claims, 7 adversarial red-team vectors, and README MathJax safety in CI.

---

## D. Competitor Research and Matrix

*Evaluated strictly from public documentation and technical literature. Proprietary closed-source vendor binaries were not accessed or benchmarked.*

| Platform / Tool | Category | Where Competitor Is Superior | Where WATT-OSC v2.3.0 Differentiates |
| :--- | :--- | :--- | :--- |
| **ETAP / PSCAD / DIgSILENT PowerFactory** | Commercial EMT & protection suites | Full 3-phase EMT/RMS transient simulation, relay coordination, utility-certified interconnection studies. | Open-source (MIT), zero-dependency CLI/CI/MCP workflow, GPU workload phase desynchronization, SARIF & SLURM/K8s patch emission. |
| **Emerald AI / Oracle OCI / Microsoft** | Hyperscaler grid-interactive controllers | Live closed-loop utility integration, production fleet telemetry, contractual demand-response dispatch. | Transparent, inspectable, vendor-neutral algorithms (polygon lower bound, 6-solver tournament, causal energy accounting). |
| **NVIDIA DCGM / CNCF Kepler / Prometheus** | IT & GPU telemetry collectors | Native NVML/eBPF hardware instrumentation and fleet-scale TSDB storage. | High-rate (`>= 50 Hz`) spectral analysis (`0.1–20 Hz`), BESS C-rate/TCO sizing, and multi-job harmonic cancellation. |
| **Schneider Electric / Vertiv** | Physical UPS, switchgear & DCIM | UL-listed physical power hardware, switchgear, and facility BMS/EPMS deployments. | Pre-hardware software staggering that quantifies exact residual BESS/supercap CapEx before procurement. |

On identical simulated traces (`watt_osc/competitor_bench.py`), emulating publicly documented paradigms (`4-job synced cluster`, `5 MW/s` target ramp, `\$65/MWh`):
- **1 Hz IT Scraping Emulation:** Nyquist $0.5\text{ Hz}$ — misses `14.7 Hz` Dominion-class mode (`aliasing_blind_spot = True`).
- **Hardware-Only BESS Emulation:** Requires `38.15 MW` (`\$12.40M` CapEx, `\$16.74M` 10-yr TCO).
- **Dummy-Kernel Floor Clamping Emulation:** Burns `13.92%` extra energy (`13.56 MW`, `\$7.72M/yr` wasted electricity).
- **WATT-OSC Stagger + Residual BESS:** `-81.38%` AC RMS, `0.0%` periodic energy overhead, `10.47 MW` residual BESS (`\$2.63M` CapEx — `\$9.77M` CapEx saved, `\$12.55M` 10-yr TCO saved).

---

## E. Architecture

```text
watt_osc/
  models.py              # Core dataclasses (TraceData, JobWaveform, LimitProfile, Finding)
  ingestion.py           # Telemetry validation (NaN/Inf, gaps, clock jitter) & Prometheus/DCGM/COMTRADE adapters
  io_utils.py            # CSV/JSON trace & multi-job loaders and profile resolution
  time_domain.py         # dP/dt ramps, dynamic swing, crest factor, step spikes, 3-phase checks
  spectral.py            # Radix-2 FFT, Welch PSD, STFT spectrogram, Haar MRA, interharmonics
  grid_physics.py        # SCR, X/R-aware dV/V%, THDL%, spectral entropy, mitigation economics
  workload.py            # GPU workload-to-grid cross-correlation & synchronization risk scoring
  stagger.py             # Multi-algorithm constrained phase optimizer (periodic & causal linear modes)
  discovery.py           # Sparse-harmonic phasor solver, robust minimax, exact polygon lower bound
  bess.py                # Multi-chemistry & hybrid Supercap+LFP BESS sizing with 10-yr NPV TCO
  forecasting.py         # AR(p) Yule-Walker, Holt double-exp, 1D Kalman + CUSUM change-point detection
  simulator.py           # Synthetic AI power waveform generator & multi-campus digital twin
  compliance.py          # Multi-standard (NERC/IEEE/IEC) readiness packet builder
  nerc.py                # NERC Level 3 Large Loads Alert readiness scorecard
  scheduler_patch.py     # Sanitized ENV, SLURM (--begin), and RFC-1123 Kubernetes Job emitters
  sarif.py               # SARIF 2.1.0 security/CI report emitter
  tournament.py          # Constraint-gated 6-algorithm optimization tournament
  self_optimizer.py      # Adaptive meta-optimizer with post-solve constraint auditing & fallback
  research_engine.py     # Paired multi-seed hypothesis runner & harmonic-bin ablation engine
  competitor_bench.py    # Public-methodology paradigm comparison harness
  adversarial.py         # Executable 7-vector numerical, physics, DAG, and security red-team suite
  validation_pipeline.py # Provenance-gated (measured/simulated/synthetic) dataset pipeline + Fingrid 10 Hz CSV
  multi_campus.py        # Carbon-price, tariff, RTT, WAN, and GPU-headroom multi-campus placement
  scientific_audit.py    # Executable claim DB, MathJax lint, and adversarial audit runner
  cli.py                 # 15-subcommand CLI interface
  mcp_server.py          # Sandboxed 11-tool JSON-RPC 2.0 MCP server over stdio
```

---

## F. Mathematical Foundations

1. **Exact Periodic Energy Conservation (`stagger.py`, Class A — `CLM-01`):** For $M$ periodic job waveforms $p_m(t)$ of length $N$ and integer circular shifts $s_m$:
$$\frac{1}{N} \sum_{t=0}^{N-1} \sum_{m=1}^{M} p_m\big((t - s_m) \bmod N\big) = \frac{1}{N} \sum_{t=0}^{N-1} \sum_{m=1}^{M} p_m(t)$$

2. **Exact Harmonic Cancellation Lower Bound (`discovery.py`, Class A — `CLM-11`):** By the complex polygon/triangle inequality on DFT bin $k$ with complex phasors $P_m[k]$:
$$A_{\min}[k] = \max\!\left(0,\; \max_m |P_m[k]| - \sum_{m \neq m^*} |P_m[k]|\right)$$
If $A_{\min}[k] > 0$, zero-amplitude software cancellation at bin $k$ is mathematically impossible and `hardware_required_certificate = True` is raised.

3. **Causal Non-Periodic Energy Accounting (`stagger.py`):** When `periodic=False`, delaying job $m$ by $s_m$ samples introduces pre-launch idle energy $E_{\text{idle}} = \sum_m P_{\text{idle},m} s_m \Delta t / 3600$ and defers tail work $E_{\text{tail}}$ past the fixed window $N$. `stagger.py` reports both explicitly and sets `exact_energy_conserved = False` whenever $E_{\text{idle}} > 0$ or $E_{\text{tail}} > 0$.

4. **Welch PSD & Parseval Verification (`spectral.py`, Class B — `CLM-02`, `CLM-03`):** Uses periodic Hann windows, 50% overlap, linear detrending, and one-sided energy normalization; numerically verified against `scipy.signal.welch` to `< 1e-6` relative error (`9.24e-14` max abs diff on pure-tone benchmark).

5. **Thevenin Voltage-Sag Screening (`grid_physics.py`):**
$$\frac{\Delta V}{V} \approx \frac{\Delta P \cdot R + \Delta Q \cdot X}{V^2}$$
*Limitation:* Reduced-order steady-state approximation for rapid screening; not a substitute for full EMT simulation.

6. **Physically Constrained BESS Sizing (`bess.py`, Class B — `CLM-04`):** Anchors grid power at $\bar{P}$ and enforces hard per-chemistry C-rate floors:
$$E_{\text{nameplate}} = \max\!\left(\frac{E_{\text{usable}}}{\text{DoD}},\; \frac{P_{\text{rated}}}{C_{\max}}\right)$$

---

## G. Signal Intelligence

- **Module:** `watt_osc/spectral.py`, `watt_osc/time_domain.py`
- **Capabilities:** Radix-2 FFT amplitude spectrum, Welch PSD, STFT time-frequency spectrogram, Haar wavelet multi-resolution analysis (MRA), interharmonic detection, Nyquist aliasing guards, $dP/dt$ ramp-rate analysis, crest factor, dynamic swing, and 3-phase imbalance checks (never fabricating missing phase channels).
- **Tests:** `tests/test_watt_osc.py`, `tests/test_math_physics.py`, `tests/test_engines_v2.py`, `tests/test_v23_verification.py`.

---

## H. Grid Stability Engine

- **Module:** `watt_osc/grid_physics.py`
- **Capabilities:** Short-Circuit Ratio (SCR), $X/R$-aware voltage sag ($\Delta V/V\%$), total harmonic distortion of load (THDL%), spectral entropy, coherent resonance detection, and 4-way mitigation economics comparison (`compare_mitigations`).

---

## I. AI Workload Intelligence

- **Module:** `watt_osc/workload.py`
- **Capabilities:** Cross-correlates GPU cluster step/checkpoint cadences with substation power oscillations to score synchronization risk and isolate offending rack groups.

---

## J. Workload Phase Desynchronization

- **Modules:** `watt_osc/stagger.py`, `watt_osc/discovery.py`, `watt_osc/tournament.py`, `watt_osc/self_optimizer.py`
- **Solvers:** `coordinate_descent`, `simulated_annealing`, `differential_evolution`, `genetic_algorithm`, `spectral_phasor`, `robust_minimax`, and `auto` / `SelfOptimizingScheduler`.
- **Constraints:** Acyclic DAG precedence (`depends_on`), `max_shift_s`, priority weights, facility `peak_cap_mw`, cluster `gpu_budget`, per-job `deadline_s`, and optional frequency-selective `target_band_hz`.
- **When It Works vs. Fails:** Highly effective when $M \ge 2$ comparable periodic jobs share a bus (`-80%` to `-97%` AC RMS reduction in simulation). Provably cannot cancel a single monolithic job ($M=1$) or an unbalanced dominant load where $A_{\min}[k] > 0$ — in which case `hardware_intervention_required = True` is flagged automatically.

---

## K. Predictive Optimization

- **Module:** `watt_osc/forecasting.py`
- **Capabilities:** Held-out model selection across `AR(p)` Yule-Walker, Holt double exponential smoothing, and 1D Kalman filter, paired with 95% prediction intervals and two-sided CUSUM change-point detection.

---

## L. BESS and Hybrid Storage

- **Module:** `watt_osc/bess.py`
- **Technologies:** `lfp` (`2C`), `lto` (`6C`), `flywheel` (`60C`), `supercapacitor` (`120C`), plus **Hybrid Ultracapacitor (HF pulse) + LFP (LF energy)** frequency-split sizing with 10-year NPV lifecycle TCO, cycle/calendar replacement modeling, ramp-rate sensitivity sweeps, and user parameter overrides (`overrides_applied`).

---

## M. Digital Twin and Simulation

- **Modules:** `watt_osc/simulator.py`, `watt_osc/multi_campus.py`
- **Capabilities:** Generates reproducible synthetic waveforms (`dominion`, `checkpoint`, `healthy`, `disconnect`, noisy/multi-job clusters), multi-campus substation digital twins, and carbon-price-aware (`carbon_price_usd_per_tonne`) multi-campus job migration under hard RTT, WAN transfer, deadline, GPU, and transmission headroom gates.

---

## N. Grid Interconnection and Compliance

- **Modules:** `watt_osc/compliance.py`, `watt_osc/nerc.py`
- **Capabilities:** Emits structured engineering readiness packets for NERC Level 3 Large Loads Alert, IEEE 519/2800 screening, and IEC flicker/interharmonic indicators. *Advisory engineering checklists only — not legal or regulatory certification.*

---

## O. Data Integrations

- **Modules:** `watt_osc/ingestion.py`, `watt_osc/io_utils.py`, `watt_osc/validation_pipeline.py`
- **Adapters:** Standard CSV/JSON traces, Prometheus/DCGM JSON metrics, COMTRADE ASCII `.cfg`/`.dat`, and Fingrid CC BY 4.0 `10 Hz` (`0.1 s`) public grid frequency CSVs (`load_fingrid_csv`), with strict `measured` / `simulated` / `synthetic` provenance gating.

---

## P. MCP and AI Automation

- **Module:** `watt_osc/mcp_server.py`
- **Capabilities:** Sandboxed JSON-RPC 2.0 server over stdio exposing **12 tools**: `watt_osc_analyze`, `watt_osc_validate_trace`, `watt_osc_stagger`, `watt_osc_bess_size`, `watt_osc_grid_impact`, `watt_osc_forecast`, `watt_osc_compare_mitigations`, `watt_osc_compliance_report`, `watt_osc_nerc_report`, `watt_osc_scientific_audit`, `watt_osc_algorithm_tournament`, and `watt_osc_sync_risk`. Every response carries `_safety_boundary: {"direct_grid_control": false, "human_approval_required": true, "advisory_only": true}`.

---

## Q. Security

- **Path Traversal Prevention:** All MCP file reads are strictly confined to `--allowed-root` via `_resolve_safe_path()`.
- **Shell & YAML Injection Prevention:** `scheduler_patch.py` enforces strict regex allowlists (`^[A-Za-z0-9_.-]{1,64}$`), converts Kubernetes names to valid RFC-1123 lowercase DNS labels, rejects non-finite/negative shifts, and enforces finite numeric validation across all engines.
- **Adversarial Verification:** 7/7 executable red-team checks pass in `watt_osc/adversarial.py` (`1e155` overflow, NaN/Inf, invalid BESS physics, non-positive sample rate, cyclic DAGs, shell injection, MCP path traversal).

---

## R. Installation

Requires **Python 3.10+** (zero external runtime dependencies):

```bash
git clone https://github.com/metopq/watt-osc.git
cd watt-osc
pip install -e .
```

Or run directly without installation:

```bash
python3 -m watt_osc --help
```

---

## S. Complete CLI Reference

| Command | Purpose |
| :--- | :--- |
| `watt-osc analyze <trace>` | Full time-domain + FFT/Welch/STFT/Haar audit (`text`, `json`, `sarif`) |
| `watt-osc validate <trace>` | Telemetry quality audit (NaN/Inf, gaps, clock jitter, outliers) |
| `watt-osc stagger <jobs.json>` | Constrained phase optimization (`--method`, `--non-periodic`, `--peak-cap-mw`, `--gpu-budget`) |
| `watt-osc bess-size <trace>` | Single-chemistry & hybrid BESS sizing + 10-yr NPV TCO |
| `watt-osc grid-impact <trace>` | SCR, X/R-aware $\Delta V/V\%$, THDL%, spectral entropy |
| `watt-osc forecast <trace>` | AR(p)/Holt/Kalman held-out forecast + CUSUM change points |
| `watt-osc compare-mitigations <jobs.json>` | Compare Baseline vs Floor Clamping vs BESS vs WATT-OSC |
| `watt-osc emit-patch <jobs.json>` | Emit sanitized `env`, `slurm` (`--begin`), or RFC-1123 `k8s` manifests |
| `watt-osc simulate` | Generate synthetic waveform CSV (`dominion`, `checkpoint`, `healthy`) |
| `watt-osc twin` | Multi-campus substation digital twin CSV export |
| `watt-osc compliance <trace>` | Multi-standard NERC/IEEE/IEC readiness packet |
| `watt-osc nerc-report <trace>` | NERC Level 3 Alert readiness scorecard |
| `watt-osc audit` | Run executable claim DB, MathJax lint, and 7-vector adversarial audit |
| `watt-osc sync-risk <jobs.json>` | Detect pairwise multi-job power synchronization correlation & risk |
| `watt-osc tournament <jobs.json>` | Run constraint-gated 6-algorithm phase-optimization tournament |
| `watt-osc mcp` | Launch sandboxed 11-tool JSON-RPC 2.0 MCP server over stdio |

---

## T. Python API

```python
from watt_osc.simulator import simulate_trace
from watt_osc.bess import size_bess
from watt_osc.io_utils import load_jobs
from watt_osc.stagger import optimize_phase_stagger
from watt_osc.discovery import compute_harmonic_cancellation_bound

trace = simulate_trace("dominion", duration_s=10.0, sample_rate_hz=50.0, seed=42)
bess = size_bess(trace, target_ramp_mw_per_s=5.0)
print(bess["recommended_technology"], bess["indicative_capex_usd"])

jobs, sr = load_jobs("examples/synced_4job_cluster.json")
bound = compute_harmonic_cancellation_bound(jobs, sr)
result = optimize_phase_stagger(jobs, sr, method="auto", periodic=True)
print(bound["irreducible_ac_rms_lower_bound_mw"], result["reduction_pct"]["ac_rms_mw"])
```

---

## U. GitHub Actions

Add `watt-osc` directly to CI workflows (`.github/workflows/ci.yml` runs all 78 tests, CLI smoke tests, `BENCHMARKS/run_benchmarks.py`, and `watt-osc audit` on Python 3.10, 3.11, and 3.12):

```yaml
- uses: metopq/watt-osc@v2.3.0
  with:
    trace: examples/dominion_class_14_7hz.csv
    profile: balanced
    format: sarif
    output: watt-osc.sarif
    fail-on: error
```

---

## V. Benchmarks

Reproduce all benchmarks offline via `PYTHONPATH=. python3 BENCHMARKS/run_benchmarks.py`:

| Benchmark Metric | Measured Value (v2.3.0, Python 3.11) |
| :--- | :--- |
| Full analysis (`1,000` / `4,000` / `16,000` samples) | `159.0 ms` / `841.2 ms` / `3,843.4 ms` (`0.23`–`3.34 MB` peak RAM) |
| Welch PSD vs `scipy.signal.welch` | Max abs diff `9.24e-14` (`1.09e-15` relative) |
| Sparse-harmonic phasor vs coordinate descent (`H-PHASOR-SPEED`) | `4.78x` speedup (`1.0` speed win rate, Cohen's $d = 1.517$) |
| 1,000-job harmonic cancellation lower bound (`test_scalability_1000_jobs_harmonic_bound`) | `< 2.0 s` exact polygon bound computation |
| 4-job cluster mitigation (`compare_mitigations`) | `-85.37%` AC RMS, `31.30 MW` BESS saved, `\$10.17M` CapEx / `\$13.87M` 10-yr TCO saved |

---

## W. Testing

Run the complete **78-test** regression, physics, security, CLI, MCP, and scalability suite:

```bash
python3 -m unittest discover -s tests -v
python3 -m watt_osc audit --format text
PYTHONPATH=. python3 BENCHMARKS/run_benchmarks.py
```

---

## X. Known Limitations

1. **No Live `>= 50 Hz` AI-Campus Field Dataset (`CLM-10`, Class F):** Sub-synchronous (`10–20 Hz`) validation uses synthetic Dominion-class waveforms and public `10 Hz` Fingrid frequency data; live hyperscale substation DFR + GPU telemetry validation remains open.
2. **Reduced-Order Grid Model:** `grid_physics.py` is a fast screening model, not an EMT transient solver.
3. **Advisory-Only Control & Compliance:** No automated breaker/dispatch actuation; no legal certification.
4. **Causal Non-Periodic Overhead:** Shifting finite-horizon non-periodic jobs incurs explicit `idle_padding_energy_mwh` and `tail_deferred_energy_mwh`.

---

## Y. Research Roadmap

- **STABLE Track:** Maintain zero-dependency offline core, 73+ regression tests, green multi-Python CI, and strict claim verification.
- **RESEARCH Track:** Ingest anonymized `>= 50 Hz` utility DFR + GPU power traces to close `CLM-10`, evaluate MPC rolling-horizon schedulers under live LMP pricing, and expand hybrid thermal/supercap co-optimization.

---

## Z. License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Rashid (`@metopq`).

- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) | **Security:** [SECURITY.md](SECURITY.md) | **Citation:** [CITATION.cff](CITATION.cff) | **AI Index:** [llms.txt](llms.txt) | **Demo Walkthrough:** [LAUNCH/DEMO_WALKTHROUGH.md](LAUNCH/DEMO_WALKTHROUGH.md)
