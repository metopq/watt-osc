# Contributing to WATT-OSC

Thank you for your interest in contributing to **WATT-OSC** (`https://github.com/metopq/watt-osc`).

## Development Setup (Zero Runtime Dependencies)
Requires Python 3.10+:

```bash
git clone https://github.com/metopq/watt-osc.git
cd watt-osc
pip install -e . --no-deps
python3 -m unittest discover -s tests -v
python3 -m watt_osc audit --format text
PYTHONPATH=. python3 BENCHMARKS/run_benchmarks.py
```

Optional development-only reference verification (for Welch PSD differential checks):
```bash
pip install numpy scipy
```

## Engineering Tracks & Acceptance Policy
- **STABLE Track (`main`):** All changes must preserve zero external runtime dependencies, pass all unit/physics/security/E2E tests, pass `python3 -m watt_osc audit`, and avoid dimensionally inconsistent equations or unverified claims.
- **RESEARCH Track:** New optimization or forecasting algorithms must include controlled multi-seed experiments (`watt_osc/research_engine.py`) and constraint-gated tournament evaluation (`watt_osc/tournament.py`).
- **Scientific Honesty:** Classify new claims in `RESEARCH/CLAIM_VERIFICATION_DB.json` (`A` Mathematically Proven through `F` Unverified). Never present simulated results as live field measurements.

## Good First Issues
- Add additional public power-quality / grid-frequency CSV adapters (with explicit license & Nyquist provenance checks) to `watt_osc/validation_pipeline.py`.
- Expand COMTRADE binary/ASCII edge-case test coverage in `tests/test_ingestion_security.py`.
- Add thermal derating curves to `watt_osc/bess.py` with documented datasheet sources.
