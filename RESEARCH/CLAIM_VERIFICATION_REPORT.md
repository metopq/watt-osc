# Stage 16 — Scientific Claim Verification Report

Every material engineering claim in `watt-osc` is cataloged in `RESEARCH/CLAIM_VERIFICATION_DB.json` and programmatically audited by `tests/test_stage16_claims.py`.

| Claim ID | Class | Summary | Evidence & Source | Known Limitation |
| :--- | :---: | :--- | :--- | :--- |
| `CLM-01` | **A** (Proven) | Exact 0.0% energy overhead in periodic phase stagger | `stagger.py`, `test_math_physics.py` | Periodic stationary workloads only |
| `CLM-02` | **B** (Num. Verified) | Periodic Hann Welch PSD matches SciPy (`rel_diff = 1.088e-15`) | `spectral.py`, `test_math_physics.py` | Requires uniform sampling |
| `CLM-03` | **B** (Num. Verified) | Exact AC RMS (`0.00%` error) + Welch Parseval (`+0.006%`) | `spectral.py`, `test_math_physics.py` | Leakage on very short traces (`N<64`) |
| `CLM-04` | **B** (Num. Verified) | Hard BESS C-rate ceilings & mean-anchored invariance (`0.9832x`) | `bess.py`, `test_math_physics.py` | No BMS cell-level thermal model |
| `CLM-05` | **D** (Simulation) | `spectral_phasor` 6.79x speedup vs CD (`9.7 ms`, `-84.75%` AC RMS) | `discovery.py`, `test_stage11_discovery.py` | Simulated multi-job cluster |
| `CLM-06` | **D** (Simulation) | 4-job stagger saves \$10.17M CapEx / \$13.87M 10-yr TCO | `grid_physics.py`, `benchmarks/run_benchmarks.py` | Synthetic trace; price/assumption sensitive |
| `CLM-07` | **D** (Simulation) | AR(6) held-out RMSE `0.0431 MW` on `dominion` | `forecasting.py`, `test_engines_v2.py` | Stationary periodic regimes only |
| `CLM-08` | **B** (Num. Verified) | MCP sandbox, 25 MB cap, read-only boundary, injection rejection | `mcp_server.py`, `test_ingestion_security.py` | Application-layer (pair with container) |
| `CLM-09` | **D** (Simulation) | Multi-campus migration selective benefit vs WAN/RTT rejection | `multi_campus.py`, `test_stage15_multi_campus.py` | Static nodal prices & WAN BW |
| `CLM-10` | **F** (Open Gap) | Live 50+ Hz POI + synchronized frontier AI cluster field validation | `validation_pipeline.py`, `REAL_WORLD_DATASETS.md` | No open-access paired public dataset exists |

### Downgrades Enforced
- All economic savings (`CLM-06`) and optimizer reductions (`CLM-05`, `CLM-07`, `CLM-09`) are strictly classified as **`Class D` (Supported by Simulation)**—never marketed as field measurements.
- Real-world paired POI + AI-schedule validation (`CLM-10`) is explicitly marked **`Class F` (Open Validation Gap)**.
