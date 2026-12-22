# Documentation Inconsistencies Audited & Resolved (v2.3.0)

1. **README Version & Structure Drift:** Previous `README.md` mixed v2.0/v2.1/v2.2 section numbering and lacked dedicated A–Z subsystem reference sections for newly added `audit` and `tournament` CLI/MCP commands and causal energy accounting. **Resolved:** Reconstructed `README.md` with authoritative Sections A–Z matching v2.3.0 code.
2. **Stale Tool & Test Counts:** Earlier docs cited 9 MCP tools and 56 or 64 tests. **Resolved:** Updated across README and `FINAL_AUDIT/` to exact live counts (**15 CLI subcommands, 11 MCP tools, 73 passing tests**).
3. **Stale Benchmark Path:** Earlier docs and CI referenced lowercase `benchmarks/run_benchmarks.py`. **Resolved:** Standardized everywhere to `BENCHMARKS/run_benchmarks.py`.
4. **Energy-Conservation Scope:** Clarified everywhere that `0.0%` energy overhead is an exact mathematical identity (Class A) for periodic circular shifting only, while causal linear shifting reports exact `idle_padding_energy_mwh` and `tail_deferred_energy_mwh`.
