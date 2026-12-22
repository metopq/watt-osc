# Bugs Fixed & Remaining Technical Limitations (v2.3.0)

## Repaired Defects
| ID | Module | Defect | Verification Test |
| :--- | :--- | :--- | :--- |
| BUG-01 | `BENCHMARKS/run_benchmarks.py`, `.github/workflows/ci.yml` | Lowercase/uppercase path collision & missing `sys.path` root on Linux CI | CI green on Python 3.10/3.11/3.12 |
| BUG-02 | `watt_osc/bess.py` | `size_bess()` silently ignored custom `capex_usd_per_kwh`, `capex_usd_per_kw`, `round_trip_efficiency`, `usable_soc_window` | `test_bess_custom_overrides_applied` |
| BUG-03 | `watt_osc/stagger.py` | Non-periodic linear shift lacked explicit `idle_padding_energy_mwh` & `tail_deferred_energy_mwh` accounting, GPU budget, and deadline gates | `test_stagger_causal_non_periodic_energy_accounting`, `test_stagger_gpu_budget_and_deadline_constraints` |
| BUG-04 | `watt_osc/scheduler_patch.py` | Invalid RFC-1123 K8s labels for uppercase/underscore IDs; hardcoded `v2.0.0`; missing SLURM `--begin` | `test_scheduler_patch_k8s_dns_1123_and_slurm_begin` |
| BUG-05 | `watt_osc/mcp_server.py` | Circular import when exposing `scientific_audit` | Resolved via lazy import; `test_cli_audit_tournament_and_mcp_11_tools` |

## Remaining Honest Limitations
1. **No Public >= 50 Hz AI-Campus DFR + GPU Telemetry Dataset (`CLM-10`, Class F):** Real-world sub-synchronous (`10–20 Hz`) field validation on a live hyperscale AI substation remains unverified outside synthetic/simulated traces and 10 Hz public Fingrid grid frequency data.
2. **Reduced-Order Grid Physics:** `grid_physics.py` uses Thevenin short-circuit approximation ($\Delta V/V pprox (\Delta P \cdot R + \Delta Q \cdot X)/V^2$); it is not a full EMT/phasor-domain transient solver like PSCAD, ETAP, or DIgSILENT PowerFactory.
3. **Advisory-Only Compliance & Control:** `nerc.py` and `compliance.py` emit engineering readiness checklists, not legal NERC/IEEE/IEC certification. `mcp_server.py` enforces `direct_grid_control: false`.
4. **Circular vs Causal Energy Conservation:** Exact `0.0%` energy overhead holds mathematically only in stationary periodic circular shifting. In causal finite-horizon shifting (`periodic=False`), pre-launch idle wait energy (`idle_padding_energy_mwh`) and deferred tail energy (`tail_deferred_energy_mwh`) are explicitly reported.
