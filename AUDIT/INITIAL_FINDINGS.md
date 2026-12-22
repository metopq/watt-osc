# Stage 0 — Initial Forensic Findings (Pre-Modification)

Every finding below was reproduced quantitatively against the unmodified v1.1.0 codebase using Python 3.11.2, NumPy 2.1.3, and SciPy 1.15.2.

## 1. Confirmed Mathematical & Physics Bugs

### Finding F-01 (HIGH): +24.00% AC RMS Overcount in `spectral.py` (Parseval Violation)
- **Location:** `watt_osc/spectral.py`, lines 139–141 (`ac_energy = sum(a * a for a in amps[1:])`).
- **Measured error:** On `simulate_trace("dominion", duration_s=20.0, sample_rate_hz=50.0, base_mw=100.0)`:
  - True time-domain AC RMS (`np.std(p, ddof=0)`): **`7.0711 MW`**
  - Reported by `spectral.py`: **`8.7679 MW`** (**`+24.00%` error**)
- **Root cause:** `compute_amplitude_spectrum` applies a Hann window and zero-pads `N=1000` to `N_FFT=1024`. Summing `amps[k]^2 / 2` across all bins double-counts correlated spectral leakage lobes (Hann Equivalent Noise Bandwidth = 1.5 bins) and zero-pad interpolation.
- **Required fix:** Compute `ac_rms_mw` directly from time-domain variance (`sqrt(mean((x - mu)^2))`) and cross-verify against Parseval-normalized Welch PSD integral (`sqrt(integral(PSD df))`).

### Finding F-02 (MEDIUM): Periodic vs. Symmetric Hann Window Drift in `compute_welch_psd`
- **Location:** `watt_osc/spectral.py`, `hann_window(n)`.
- **Measured error:** Compared against `scipy.signal.welch(..., window='hann', nperseg=256, noverlap=128)`:
  - `max_abs_diff = 0.148682 MW^2/Hz` (**`0.1752%` relative error**).
- **Root cause:** `hann_window` uses `2*pi*i/(n-1)` (symmetric) instead of `2*pi*i/n` (periodic / DFT-even), which is standard for FFT/Welch spectral estimation.
- **Required fix:** Add `periodic: bool = True` to `hann_window` and use `periodic=True` for FFT/Welch/STFT, verifying `< 1e-10` relative agreement against `scipy.signal.welch`.

### Finding F-03 (CRITICAL): Physically Impossible C-Rate (`4,573.64C`) & Mispriced Supercapacitors in `bess.py`
- **Location:** `watt_osc/bess.py`, lines 60–75.
- **Measured output:** On `dominion` trace (`target_ramp=5.0 MW/s`), `bess.py` outputs:
  - `rated_power_mw = 14.0838 MW`, `nameplate_energy_mwh = 0.003079 MWh`, **`effective_c_rate = 4573.64C`**!
  - Even commercial ultracapacitor modules operate around **30C–180C** continuous pulse duty (LTO ~4C–10C, LFP ~0.5C–2C). A 4,573C rating is physically impossible.
  - Furthermore, `indicative_capex_usd` priced supercapacitors using LFP battery `$/kWh` (`$280/kWh`), dramatically understating energy cost for high-power technologies, and ignored cycle degradation, calendar aging, and 10-year replacement lifecycle cost (LCOS / NPV TCO).
- **Required fix:** Enforce physical per-technology C-rate ceilings (`LFP <= 2C`, `LTO <= 6C`, `Supercapacitor <= 120C`, `Flywheel <= 60C`) so `nameplate_mwh = max(energy_driven_mwh, rated_power_mw / max_c_rate)`, use technology-specific `$/kW` + `$/kWh` + cycle-life/calendar-life replacement TCO, and support **Hybrid BESS (Supercap + LFP)** splitting high-frequency vs. low-frequency duty!

### Finding F-04 (HIGH): 3.32x BESS Sizing Bias from Arbitrary Start Sample (`grid[0] = p[0]`)
- **Location:** `watt_osc/bess.py`, line 31 (`grid = [p[0]] * n`).
- **Measured error:** Shifting the exact same periodic waveform to start at its peak instead of its mean changed `nameplate_energy_mwh` from **`0.003079 MWh`** to **`0.010212 MWh`** (**`3.32x` inflation**).
- **Root cause:** Anchoring the rate-limited grid envelope at `p[0]` creates an artificial transient offset when `p[0] != mean(p)`.
- **Required fix:** Anchor `grid[0]` at the initial steady-state mean (or short causal warm-up mean) and enforce zero-net-drift energy balance over steady-state windows.

### Finding F-05 (HIGH): MCP Server Path Traversal & Unbounded Execution Risk
- **Location:** `watt_osc/mcp_server.py`, `_handle_tool_call`.
- **Issue:** Any `trace_path` or `jobs_path` passed by an LLM agent is opened directly without checking allowed root directories, file size limits, or audit logging.
- **Required fix:** Add `--allowed-root` (defaulting to current working directory), canonical `Path.resolve()` containment checks, max-file-size guard, structured audit logging, and explicit `human_approval_required: true` operational safety metadata.

### Finding F-06 (MEDIUM): Silent Acceptance of Invalid Telemetry & Irregular Timestamps
- **Location:** `watt_osc/io_utils.py`, `watt_osc/time_domain.py`.
- **Issue:** `dt <= 0` is silently skipped; `NaN`, `Inf`, negative power values, sensor dropouts, clock jitter, and non-uniform timestamps are never flagged or rejected.
- **Required fix:** Build a dedicated ingestion validation layer (`watt_osc/ingestion.py`) that detects missing samples, duplicate/non-monotonic timestamps, clock drift/jitter, NaN/Inf, negative MW, outliers, and supports CSV, JSON, COMTRADE, Prometheus, DCGM, Slurm, and Kubernetes formats.

### Finding F-07 (MEDIUM): Phase Optimizer Limitations in `stagger.py`
- **Location:** `watt_osc/stagger.py`.
- **Issues:**
  1. Only 2-pass greedy coordinate descent (no comparison against Simulated Annealing or Multi-Start / Differential Evolution).
  2. Circular shift wraps end-of-window to start-of-window (valid for periodic steady-state cycles, invalid for non-periodic ramp/checkpoint transients).
  3. No job dependency constraints, priority weights, or thermal/rack power caps.
  4. Never explicitly reports when phase staggering **cannot** solve the problem (e.g., single monolithic 100 MW job where $M=1$, or when all jobs are locked by dependencies).
