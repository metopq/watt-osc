# WATT-OSC Public Launch Campaign (Evidence-Backed, Zero-Spam)

*All figures below are verified from `v2.3.0` offline simulations (`examples/synced_4job_cluster.json`, `BENCHMARKS/run_benchmarks.py`) and clearly labeled as simulated where live field telemetry is unavailable.*

## 1. X / Twitter Thread (Technical Hook)
**Tweet 1 (Hook):**
Synchronized AI training clusters don't just draw huge steady power — they create `0.1–20 Hz` megawatt oscillations (including Dominion-class `14.7 Hz` modes) that `1 Hz` IT power scrapers literally cannot see due to Nyquist aliasing ($f_N = 0.5	ext{ Hz}$).

I built **WATT-OSC** (`v2.3.0`) — a zero-dependency open-source Python platform (MIT) to analyze, desynchronize, and size storage for AI data center power oscillations. 🧵👇

**Tweet 2 (What it does):**
Instead of burning ~14% extra electricity on dummy-kernel floor clamping or over-sizing hardware-only batteries, WATT-OSC staggers independent jobs in phase first, then sizes residual LFP / LTO / flywheel / supercapacitor storage under hard C-rate ceilings.

**Tweet 3 (Verified Math & Simulation):**
- Exact Class A polygon lower bound proves *before solving* when software cancellation is mathematically impossible (`hardware_required_certificate`).
- Welch PSD verified to `< 1e-6` relative error vs `scipy.signal.welch`.
- Simulated 4-job cluster: `-85.37%` AC RMS, `31.3 MW` residual BESS avoided.
- 78/78 tests passing, 16 CLI commands, 12 sandboxed MCP tools, SARIF 2.1.0 GitHub Action.

**Tweet 4 (Honesty & CTA):**
Honest scope: reduced-order grid screening (not EMT like PSCAD/ETAP) and live `>= 50 Hz` public AI-campus DFR + GPU telemetry remains an open field-validation gap (`CLM-10`). If you have anonymized high-rate power traces or want to test it in CI:
https://github.com/metopq/watt-osc

## 2. Hacker News (`Show HN`)
- **Title:** `Show HN: WATT-OSC – Zero-dependency Python platform for AI data center power oscillations`
- **Body:**
  Hi HN — I built WATT-OSC (MIT, Python 3.10+, zero runtime dependencies) to explore a specific grid-stability problem: large synchronous AI training clusters create 0.1–20 Hz megawatt swings that standard 1 Hz IT telemetry aliases away.

  What's actually implemented and tested (78/78 tests, `python -m watt_osc audit`):
  - High-rate signal analysis: Radix-2 FFT, Welch PSD (verified `< 1e-6` vs SciPy), STFT, Haar MRA, and Nyquist aliasing checks.
  - Constrained phase desynchronization: dimensionless baseline-normalized multi-objective solver (`coordinate_descent`, `simulated_annealing`, `differential_evolution`, `genetic_algorithm`, `spectral_phasor`, `robust_minimax`) with DAG, GPU budget, deadline, and explicit causal non-periodic energy accounting.
  - Exact complex polygon lower bound (`compute_harmonic_cancellation_bound`) that certifies when software staggering cannot cancel a dominant harmonic.
  - Physically constrained BESS sizing (hard C-rate floors for LFP/LTO/flywheel/supercap + hybrid split + 10-yr NPV TCO).
  - 16 CLI commands, 12 sandboxed MCP tools (`direct_grid_control: false`), and SARIF 2.1.0 GitHub Action.

  Limitations we state up front: reduced-order Thevenin grid screening (not an EMT solver like PSCAD/ETAP), indicative BESS screening, and no live `>= 50 Hz` public AI-campus DFR + GPU dataset yet (`CLM-10` is explicitly tracked as Class F unverified). Feedback from power-systems and GPU infra engineers is very welcome: https://github.com/metopq/watt-osc

## 3. Reddit Drafts (Community-Rule Compliant)
- **Target Subreddits:** `r/PowerSystems`, `r/datacenter`, `r/MachineLearning` (`[P]` Project tag), `r/LocalLLaMA` (technical tool share).
- **Angle:** Lead with the engineering problem (Nyquist blind spot of 1 Hz IT monitoring vs 14.7 Hz sub-synchronous oscillations + exact polygon cancellation bound), link the reproducible 3-command quickstart, and ask power engineers for feedback on public `>= 50 Hz` DFR datasets.

## 4. LinkedIn Announcement
Headline: Open-sourcing **WATT-OSC (v2.3.0)** — a zero-dependency Python platform for AI data center power-oscillation analysis (`0.01–20 Hz`), constrained GPU workload phase desynchronization, and physically constrained BESS/supercapacitor screening. Includes 78 automated tests, SciPy-verified Welch PSD, SARIF 2.1.0 CI integration, and 12 advisory-only MCP tools. Built transparently with an explicit claim-verification database separating mathematical proofs, simulation results, and open field-validation gaps. Repo: https://github.com/metopq/watt-osc
