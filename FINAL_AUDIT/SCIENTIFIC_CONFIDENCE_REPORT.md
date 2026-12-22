# Stage 17 — Scientific Confidence Report (watt-osc v2.1.0)

| Subsystem | Verification Class | Confidence | Basis |
| :--- | :---: | :--- | :--- |
| FFT / Periodic Hann Welch PSD / Parseval AC RMS | **A / B** | **Very High** | Matches `scipy.signal.welch` to `1.088e-15` rel diff; `0.00%` AC RMS error; scale-invariant up to `1e155` |
| BESS C-Rate Ceilings & Mean-Anchored Sizing | **B** | **High** | Hard chemistry caps enforced; `0.9832x` start-sample invariance; invalid physics rejected |
| Security Boundaries (MCP Sandbox, Patch Sanitizer) | **B** | **High** | Path-traversal `PermissionError`, shell/YAML injection `ValueError`, read-only `_safety_boundary` |
| 6-Algorithm Tournament & Hard Constraint Gate | **B / D** | **High** | 6/6 valid solvers ranked; 6/6 rejected under impossible `peak_cap_mw` |
| Sparse-Harmonic `spectral_phasor` & `robust_minimax` | **D** | **Medium-High** | 6.79x speedup vs CD (`9.7 ms`), `0.0%` periodic energy overhead, bounded ±80 ms jitter |
| Held-Out AR($p$) / Holt / Kalman Forecasting | **D** | **Medium** | `0.0431 MW` RMSE on stationary periodic traces; lower on non-stationary real bursts |
| Multi-Campus Placement & Migration Feasibility | **D** | **Medium** | Accurately rejects infeasible RTT/WAN/deadline migrations; static tariff model |
| Live 50+ Hz POI + Production AI Cluster Field Study | **F** | **Open Gap** | Awaiting paired utility DFR COMTRADE + production Slurm/K8s trace access |
