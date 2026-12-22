# Stage 1 — Feature-by-Feature Competitive Matrix

Legend: **Strong** (verified native strength), **Partial** (limited scope or indirect), **None** (not a native feature), **N/A** (out of scope).

| Dimension | `watt-osc` (v2.0) | Emerald AI | Oracle OCI AET | MSFT+NV GB200 | Kepler+DCGM | Commercial DCIM | ETAP / PowerFactory / PSCAD | OpenDSS / pandapower |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **License / Cost** | MIT (Free) | Commercial | Proprietary | Hardware-tied | Open Source | Commercial | Commercial | Open Source |
| **Offline Zero-Dep Python Core** | **Strong** | None | None | None | None | None | None | Partial (SciPy/C) |
| **Live Telemetry Collection** | None (ingests exports) | **Strong** | **Strong** | **Strong** | **Strong** | **Strong** | Partial (SCADA) | None |
| **0.1–20 Hz FFT / Welch / STFT / MRA** | **Strong** | Partial | None | Partial | None | None | **Strong** | Partial |
| **Sampling / Aliasing Diagnostics** | **Strong** | Partial | None | None | None | None | Partial | None |
| **EMT Microsecond / Protection Relays** | **None** | None | None | None | None | None | **Strong** | Partial |
| **3-Phase / Reactive / Grid SCR** | Partial (analytical) | Partial | None | None | None | Partial | **Strong** | **Strong** |
| **Zero-Waste Phase Desync Solver** | **Strong** | None | None (pads) | None (clamps) | None | None | None | None |
| **ML Workload / Collective Correlation** | **Strong** | Partial | **Strong** | **Strong** | Partial | None | None | None |
| **Predictive Peak / Ramp Forecasting** | **Strong** (held-out) | **Strong** | Partial (5 ms) | None | None | Partial | None | None |
| **Multi-Chem Hybrid BESS TCO Sizer** | **Strong** | Partial | None | None | None | Partial | **Strong** | Partial |
| **SLURM / K8s Manifest Generation** | **Strong** | Partial (API) | None | None | None | None | None | None |
| **NERC / IEEE 519 / 2800 Readiness** | **Strong** (self-audit) | Partial | None | None | None | Partial | **Strong** (certified) | Partial |
| **CI/CD GitHub Action + SARIF 2.1.0** | **Strong** | None | None | None | None | None | None | None |
| **Sandboxed MCP AI Agent Server** | **Strong** | None | None | None | None | None | None | None |
