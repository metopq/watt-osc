# Stage 0 — Technical Debt & Risk Register

| ID | Severity | Component | Debt Description | Remediation Plan |
| :--- | :---: | :--- | :--- | :--- |
| TD-01 | Critical | `bess.py` | Unconstrained C-rate (`4,573C`) + start-sample bias (`3.32x`) + missing TCO/degradation/hybrid modeling | Rebuild `bess.py` with physical C-rate ceilings, steady-state anchor, multi-chemistry TCO (LFP, LTO, Supercap, Flywheel, Hybrid) |
| TD-02 | High | `spectral.py` | +24% Parseval AC RMS overcount; symmetric Hann; no STFT, Haar multiresolution, interharmonics, or frequency drift | Fix AC RMS & periodic Hann; add STFT, Haar DWT multiresolution, interharmonic & drift detectors |
| TD-03 | High | `mcp_server.py` | No root-directory path sandbox, no file-size cap, no audit trail, no human-approval boundary | Add path containment sandbox, size/sample limits, JSONL audit log, `human_approval_required` flag |
| TD-04 | High | `io_utils.py` | No telemetry quality checks (NaN/Inf, gaps, duplicate timestamps, clock drift, outliers); only CSV/JSON | Add `ingestion.py` with strict validation + COMTRADE, Prometheus, DCGM, Slurm, K8s adapters |
| TD-05 | Medium | `stagger.py` | Only 2-pass coordinate descent; circular-only; no job dependencies, rack thermal caps, or infeasibility detection | Add multi-algorithm solver (Coordinate Descent, Simulated Annealing, Differential Evolution), non-circular mode, dependency DAG & rack caps |
| TD-06 | Medium | `time_domain.py` | Single-sample `dP/dt` only (noise-sensitive); no rolling 1s/5s/60s ramp rates; no 3-phase/reactive/frequency support | Add rolling-window ramp analysis, 3-phase/reactive (`P, Q, S, PF, V, f`) grid stability engine |
| TD-07 | Medium | `nerc.py` | Only 4 coarse checks; lacks IEEE 519, IEEE 2800, IEC 61000-4-30, and mandatory vs. proposed provenance | Build rule-provenance compliance engine (`compliance.py`) with standard citations & limitations |
| TD-08 | Medium | `scheduler_patch.py` | Unsanitized `job_id` interpolated into Bash/YAML | Enforce strict regex validation on `job_id` / `rack_group` identifiers |
| TD-09 | Medium | Forecasting | No predictive engine for upcoming peaks, ramp breaches, or synchronization events | Add `forecasting.py` (AR(p), Holt-Winters / EWMA, 1D Kalman filter, CUSUM change-point, held-out MAE/RMSE) |
| TD-10 | Medium | Testing & Benchmarks | Only 15 unit tests; no NumPy/SciPy differential verification; no scalability/accuracy benchmark suite | Expand to 50+ tests (differential, property, security, fuzz, integration) + reproducible `BENCHMARKS/` suite |
