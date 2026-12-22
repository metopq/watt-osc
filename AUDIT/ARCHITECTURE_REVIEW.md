# Stage 0 — Architecture Review

## Current Architecture (v1.1.0)
`watt-osc` v1.1.0 is a flat single-package Python module (`watt_osc/*.py`, 12 modules) combining core DSP math, BESS heuristics, CLI formatting, and MCP I/O at the same layer.

### Strengths to Preserve
1. **Zero-dependency stdlib production core:** Runs anywhere Python 3.10+ exists (air-gapped data center jump hosts, Windows PowerShell, Linux CI, Termux) with zero wheel/C-compiler friction.
2. **Clean domain focus:** Targets the exact underserved gap between ML training schedules and sub-second 0.1–20 Hz bulk power system stability.
3. **CI/CD & Agent Native:** SARIF 2.1.0 + GitHub Action + stdio MCP server already work cleanly.

### Structural Weaknesses to Fix in v2.0.0
1. **Layer separation:** Separate into three clean logical tiers while preserving every existing import path for 100% backward compatibility:
   - **CORE (Offline Numerical & Physics Engines):** `spectral.py` (FFT, Welch, STFT, Haar MRA, interharmonics, drift), `time_domain.py`, `grid_physics.py` (SCR, `X/R`-aware `dV/V`, 3-phase/reactive/frequency), `workload.py` (accelerator/collective correlation), `stagger.py` (CD + Simulated Annealing + Differential Evolution + constraints), `forecasting.py` (AR/EWMA/Kalman/CUSUM with held-out validation), `bess.py` (physical C-rate + degradation + hybrid lifecycle TCO), `simulator.py` (multi-campus digital twin).
   - **INTEGRATIONS (Adapters & Compliance):** `ingestion.py` (strict schema/quality validation + CSV/JSON/COMTRADE/Prometheus/DCGM/Slurm/K8s), `compliance.py` + `nerc.py` (NERC Level 3 / LLWG, IEEE 519, IEEE 2800, IEC 61000-4-30), `scheduler_patch.py` (sanitized SLURM/K8s/ENV).
   - **APPLICATION (CLI, MCP, Security, Reporting):** `cli.py`, `mcp_server.py` (sandboxed, size-limited, audit-logged), `sarif.py`, `benchmarks/run_benchmarks.py`.
2. **Backward compatibility:** Every existing CLI command (`analyze`, `stagger`, `bess-size`, `grid-impact`, `compare-mitigations`, `emit-patch`, `simulate`, `nerc-report`, `mcp`) and Python import (`watt_osc.spectral`, `watt_osc.bess`, `watt_osc.nerc`, etc.) MUST remain functional.
