# Current-State Engineering Audit (WATT-OSC v2.3.0)

## 1. Verified Repository State
- **Version:** `2.3.0` (`watt_osc/__init__.py` and `pyproject.toml` synchronized).
- **License:** MIT License (`LICENSE`, author: Rashid / `@metopq`).
- **Runtime Dependencies:** Zero external runtime dependencies (Python 3.10+ standard library only); `numpy` and `scipy` are used strictly as optional development-time differential verification references.
- **CLI Subcommands:** 15 (`analyze`, `validate`, `stagger`, `bess-size`, `grid-impact`, `forecast`, `compare-mitigations`, `emit-patch`, `simulate`, `twin`, `compliance`, `nerc-report`, `audit`, `tournament`, `mcp`).
- **MCP Tools:** 11 sandboxed JSON-RPC 2.0 tools over stdio (`direct_grid_control: false`, `human_approval_required: true`, `advisory_only: true`).
- **Automated Tests:** 73/73 passing across 13 test modules (`python3 -m unittest discover -s tests -v`).

## 2. Defects Discovered & Repaired in This Audit Cycle
1. **Windows vs Linux Case-Collision (`benchmarks/` vs `BENCHMARKS/`):** `run_benchmarks.py` lived in lowercase `benchmarks/` while markdown reports lived in uppercase `BENCHMARKS/`, causing Linux CI failures when synced from case-insensitive Windows NTFS. **Fixed:** Consolidated into `BENCHMARKS/run_benchmarks.py` with explicit `sys.path` repo-root injection and updated `.github/workflows/ci.yml`.
2. **Silent Parameter Ignore in `watt_osc/bess.py`:** `size_bess()` validated `round_trip_efficiency`, `usable_soc_window`, `capex_usd_per_kwh`, and `capex_usd_per_kw`, then ignored them in `_evaluate_technology()`. **Fixed:** User overrides now apply to the LFP baseline and are surfaced in `overrides_applied` (regression test `test_bess_custom_overrides_applied`).
3. **Incomplete Causal Energy Accounting & Missing Cluster Constraints in `watt_osc/stagger.py`:** Non-periodic mode previously truncated tail samples without reporting deferred energy or idle-padding energy, and lacked GPU capacity budgets, per-job deadlines, and frequency-selective band penalties. **Fixed:** Added `energy_accounting` (`baseline_energy_mwh`, `optimized_energy_mwh`, `idle_padding_energy_mwh`, `tail_deferred_energy_mwh`, `exact_energy_conserved`), `gpu_budget`, `deadline_s`, `target_band_hz`, and `method="spectral_phasor"`.
4. **Invalid Kubernetes DNS Labels & Hardcoded Version in `watt_osc/scheduler_patch.py`:** Uppercase/underscore job IDs (e.g., `Train_Job_Alpha`) emitted invalid RFC-1123 Kubernetes `metadata.name` values, and headers hardcoded `v2.0.0`. **Fixed:** Added `_k8s_dns_label()`, preserved `watt-osc.io/original-job-id`, added SLURM `--begin=now+<N>seconds`, and used dynamic `__version__`.
5. **CLI & MCP Exposure Gap:** Stages 11–17 engines (`scientific_audit.py`, `tournament.py`) were not exposed via CLI or MCP. **Fixed:** Added `watt-osc audit`, `watt-osc tournament`, `watt_osc_scientific_audit`, and `watt_osc_algorithm_tournament`, and added `python3 -m watt_osc audit --format json` to GitHub Actions CI.
