# Stage 0 — Complete Repository Inventory

**Repository:** `metopq/watt-osc` (baseline audited: v1.1.0, 20 tracked files, 3,033 non-data lines)  
**Environment:** Python 3.11.2 (independent verification references: NumPy 2.1.3, SciPy 1.15.2)  
**Author:** Rashid  

| File | Purpose | Dependencies | Inputs | Outputs | Key Assumptions | Failure Conditions | Security / Risk | Test Coverage |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `LICENSE` | MIT License | None | N/A | Legal notice | Standard MIT terms | None | Low | N/A |
| `pyproject.toml` | Package build & CLI script metadata | `setuptools>=68` (build) | N/A | Wheel / editable install | Python `>=3.10`, zero runtime deps | Missing setuptools | Low | Verified via `python3 -m` |
| `action.yml` | GitHub Marketplace composite action | Bash, Python 3 | `trace`, `profile`, `format`, `output`, `fail-on` | `risk-score`, `finding-count`, SARIF/JSON | Inputs trusted by workflow | Shell quoting edge cases | Medium (input injection if unquoted) | Smoke-tested in CI |
| `.github/workflows/ci.yml` | CI test & smoke matrix (Py 3.10–3.12) | GitHub Actions | Repo source | Pass/fail check | Ubuntu runners | Missing smoke coverage of v1.1 cmds | Low | Live CI #1–#2 green |
| `watt_osc/__init__.py` | Package version & author metadata | None | None | `__version__`, `__author__` | Static version string | None | Low | Indirect |
| `watt_osc/__main__.py` | `python -m watt_osc` entry | `watt_osc.cli` | `sys.argv` | Process exit code | Standard module execution | Unhandled exceptions | Low | Tested in CLI test |
| `watt_osc/models.py` | Dataclasses, frequency bands, 3 utility profiles | `dataclasses`, `typing` | Numeric params | `TraceData`, `LimitProfile`, `Finding`, `JobWaveform` | Positive MW, uniform sampling | Empty trace (`len=0`) | Low | Covered via unit tests |
| `watt_osc/spectral.py` | Radix-2 FFT, Hann window, Welch PSD, band audit | `cmath`, `math`, `models` | `TraceData`, `LimitProfile` | Spectral dict + `Finding[]` | Uniform sampling; symmetric Hann | **BUG:** +24% AC RMS overcount on zero-padded FFT; symmetric vs periodic Hann (+0.175% Welch drift) | Low | 4 unit tests |
| `watt_osc/time_domain.py` | `dP/dt`, swing, crest factor, step spikes | `math`, `models` | `TraceData`, `LimitProfile` | Time-domain dict + `Finding[]` | Monotonic timestamps, finite MW | Silently skips `dt<=0`; no rolling ramp window; no NaN/Inf check | Low | 2 unit tests |
| `watt_osc/stagger.py` | 2-pass coordinate descent phase optimizer | `math`, `models`, `spectral` | `JobWaveform[]`, `sample_rate_hz` | Schedule + before/after metrics | Strict periodicity (circular shift), equal lengths, independent jobs | Local minima; no dependency/deadline constraints; wraps non-periodic edges | Low | 1 unit test |
| `watt_osc/bess.py` | Rate-limited residual BESS/supercap sizer | `math`, `models` | `TraceData`, ramp/efficiency params | MW, MWh, C-rate, CapEx dict | `grid[0]=p[0]`, uniform $/kWh for all tech | **BUG:** 4,573C impossible C-rate; 3.32x start-index bias; no degradation/TCO | Low | 1 unit test |
| `watt_osc/grid_physics.py` | SCR, `dV/V`, THDL, spectral entropy, 4-way comparison | `math`, `bess`, `spectral`, `stagger` | `TraceData` or `JobWaveform[]` | Grid impact & economics dicts | Inductive grid (`X/R >> 1`), constant $/MWh | Fails on `<8` samples; no reactive power `Q` or `X/R` sensitivity | Low | 2 unit tests |
| `watt_osc/nerc.py` | NERC Level 3 Alert 4-item readiness scorecard | `models` | `TraceData`, summaries, MW, kV | Readiness JSON | Proposed 2026 LLWG thresholds (`>=20 MW`, `>=60 kV`) | Only 4 coarse checks; no IEEE 519 / 2800 / IEC mapping | Low | 1 unit test |
| `watt_osc/sarif.py` | SARIF 2.1.0 serializer | `models` | `Finding[]`, `artifact_uri` | SARIF 2.1.0 JSON | Valid rule IDs | Hardcodes `startLine: 1` | Low | 1 unit test |
| `watt_osc/scheduler_patch.py` | Emit `env`, `slurm`, `k8s` stagger manifests | `typing` | Schedule list | Script/YAML string | Safe `job_id` strings | Unsanitized `job_id` could inject shell/YAML | Medium | 1 unit test |
| `watt_osc/simulator.py` | Deterministic 4-scenario & multi-job generator | `math`, `models` | Scenario params | `TraceData` / dict | Idealized synthetic waves | Only single-campus, no noise/disturbances/renewables | Low | Used across tests |
| `watt_osc/io_utils.py` | CSV/JSON trace, profile, job loaders & risk score | `csv`, `json`, `pathlib`, `models` | File paths | `TraceData`, `LimitProfile`, `JobWaveform[]` | Clean CSV/JSON headers | Accepts NaN/Inf/negative MW; no gap/drift/COMTRADE/DCGM/Prometheus | Medium (unbounded file read) | 1 unit test |
| `watt_osc/mcp_server.py` | Line-delimited JSON-RPC 2.0 MCP stdio server | `json`, `sys`, core modules | Stdin JSON-RPC | Stdout JSON-RPC | Local trusted client | **HIGH:** No path-traversal root restriction; no audit log; no size limit | High | 1 direct dispatch test |
| `watt_osc/cli.py` | Argparse CLI (9 subcommands) | `argparse`, `json`, core modules | CLI args | Text/JSON/SARIF/YAML + exit code | Valid CLI args | No global `--strict-validation` or security flags | Low | 1 subprocess test |
| `tests/test_watt_osc.py` | 15 unittest cases | `unittest`, `subprocess` | Synthetic traces | Pass/fail | Offline execution | No differential vs NumPy/SciPy, no fuzz/security/property/scale tests | Low | 15/15 passing |
| `README.md` | 28 KB A-to-Z documentation | Markdown + GitHub MathJax | N/A | Human docs | Accurate match to code | Needs update for mathematical corrections & Stage 1–9 evidence | Low | LaTeX macro test |
