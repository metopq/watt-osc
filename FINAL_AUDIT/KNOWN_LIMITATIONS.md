# Known Limitations & Non-Goals (v2.3.0)

1. **No Live Field Telemetry Proof (`CLM-10`, Class F):** Public `>= 50 Hz` AI-campus DFR + synchronized GPU power traces are not openly published; sub-synchronous validation relies on synthetic Dominion-class waveforms and public 10 Hz Fingrid frequency data.
2. **Reduced-Order Grid Model:** `grid_physics.py` provides fast screening (SCR, X/R-aware $\Delta V/V\%$, THDL, spectral entropy), not full EMT transient simulation.
3. **No Direct Hardware/Breaker Control:** By design, `watt-osc` is advisory-only (`direct_grid_control: false`); all SLURM/K8s patches require human engineering review.
4. **Non-Periodic Causal Boundary Cost:** In causal finite-horizon mode (`periodic=False`), shifting jobs introduces pre-launch idle wait energy and defers tail work past the observation window; `stagger.py` reports both explicitly rather than claiming zero overhead.
5. **Single Monolithic Job Limit:** When $M=1$ or one job's harmonic amplitude exceeds the sum of all other jobs (proven by `compute_harmonic_cancellation_bound`), software staggering cannot cancel the oscillation and physical storage (supercapacitor/flywheel/BESS) is required.
