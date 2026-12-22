# Stage 13 — Independent Algorithm Competition (6-Solver Tournament)

## Tournament Protocol (`watt_osc/tournament.py`)
Six independent optimization algorithms compete on **identical multi-job datasets, identical precedence constraints, identical shift bounds, and identical search budgets** across 3 seeds (`0, 1, 2`), instrumented with `time.perf_counter()` and `tracemalloc`:
1. `coordinate_descent`
2. `simulated_annealing`
3. `differential_evolution`
4. `genetic_algorithm`
5. `spectral_phasor` (Stage 11 sparse-harmonic $O(K)$ phasor solver)
6. `robust_minimax` (Stage 11 bounded timing-jitter minimax solver)

### Hard Constraint Rejection Gate
Every candidate schedule is audited post-solve by `_audit_constraints`:
- Shift bounds (`0 <= shift_s <= max_shift_s`)
- Precedence dependencies (`shift[child] >= shift[parent]`)
- Energy conservation (`energy_overhead_pct <= 0.05%`)
- Optional facility peak cap (`peak_mw <= peak_cap_mw`)

Any algorithm with `constraint_violations > 0` is **automatically disqualified** (`valid = False`), regardless of its numerical objective.

## Measured Tournament Results (8 Jobs, 250 Samples @ 25 Hz, 2 Precedence Chains, 3 Seeds)

| Rank (Valid) | Algorithm | Valid | Composite Objective $J(\mathbf{s})$ | AC RMS Reduction | Peak Harmonic Reduction | Mean Time (traced) | Peak Memory |
| :---: | :--- | :---: | ---: | ---: | ---: | ---: | ---: |
| **1 (Winner)** | **`simulated_annealing`** | PASS | **`22.685 ± 0.000`** | **`-89.42%`** | `-93.53%` | **`207.3 ms`** | `74.5 KB` |
| 2 | `robust_minimax` | PASS | `24.362 ± 2.072` | `-88.59%` | **`-93.98%`** | `738.2 ms` | `152.6 KB` |
| 3 | `coordinate_descent` | PASS | `24.627 ± 0.000` | `-88.10%` | `-92.81%` | `339.9 ms` | `79.0 KB` |
| 4 | `genetic_algorithm` | PASS | `24.898 ± 0.368` | `-87.49%` | `-92.96%` | `1,368.0 ms` | **`72.1 KB`** |
| 5 | `spectral_phasor` | PASS | `24.954 ± 0.826` | `-88.17%` | `-93.79%` | `277.3 ms` | `101.9 KB` |
| 6 | `differential_evolution` | PASS | `27.812 ± 0.000` | `-83.24%` | `-85.51%` | `392.5 ms` | `76.2 KB` |

## Infeasible-Constraint Rejection Verification
Under an impossible `peak_cap_mw = 10.0 MW` constraint on a ~100 MW cluster (`test_tournament_rejects_all_when_peak_cap_impossible`), **6/6 algorithms are rejected** (`winner = None`, `valid_algorithm_count = 0`, `rejected_algorithm_count = 6`).
