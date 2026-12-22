# Stage 1 — Competitor Technical Research

Every entry explicitly distinguishes **Verified Capabilities**, **Publicly Documented Limitations**, **Engineering Interpretation**, and **Unverified Assumptions**.

## A. Grid Flexibility Platforms

### 1. Emerald AI (`Emerald Conductor`)
- **Verified Capabilities:** Grid-flexible AI factory orchestration platform tested with NVIDIA, EPRI (`DCFlex`), PJM, Dominion, National Grid, and Oracle Cloud Infrastructure. Demonstrated up to 40% power reduction in under a minute, ~30% load shed in 30 seconds, sustained curtailment up to 10 hours, and 200+ simulated grid events across temporal, spatial, and onsite-storage flexibility.
- **Publicly Documented Limitations:** Commercial closed-source platform; targets utility-integrated macro demand-response and interconnection capacity unlocking (tens of seconds to hours) rather than open-source CI/CD pre-launch waveform linting.
- **Engineering Interpretation:** Emerald AI is **stronger** at live utility dispatch, commercial SLA enforcement, and multi-site spatial load shifting. `watt-osc` differentiates by targeting **offline, open-source, sub-second (0.1–20 Hz) spectral auditing, zero-waste phase desynchronization, and CI/SARIF/MCP automation**.
- **Unverified Assumptions:** Internal sub-second (<1 s) harmonic cancellation algorithms inside Emerald Conductor are not publicly disclosed.

## B. Hyperscaler & Silicon Power Management

### 2. Oracle OCI AET GPU Power Smoothing
- **Verified Capabilities:** Uses a lightweight GPU timing probe (**Average Elapsed Time — AET**) with ~2.5–5 ms reaction loop to detect Busy→Idle valleys and inject a cooperating secondary GPU workload to fill power dips, yielding immediately on Idle→Busy.
- **Publicly Documented Limitations:** Oracle's own engineering blog explicitly documents that **activity ≠ power** (AET measures contention/queueing, not watts), is sensitive to DVFS/P-states/OS noise, and injects supplementary compute during idle valleys (increasing energy consumption).
- **Engineering Interpretation:** OCI AET is **stronger** for single-monolithic-job millisecond dip filling inside OCI runtimes. `watt-osc` differentiates by eliminating multi-job constructive interference with **0.0% wasted energy** before resorting to padding or storage.

### 3. Microsoft Azure + NVIDIA GB200/Blackwell Power Smoothing
- **Verified Capabilities:** Co-developed hardware power smoothing in NVIDIA GB200 GPUs enforcing minimum power thresholds and bounded ramp rates with negligible training throughput impact; Microsoft's Oct 2025 architecture paper recommends a combined stack (rack energy storage for steady-state + GPU smoothing for ramp-up/down).
- **Publicly Documented Limitations:** Microsoft explicitly notes that hardware smoothing **consumes additional energy**, is tied to GB200+ silicon (leaving H100/H200/MI300/TPU/mixed fleets uncovered), and existing hardware alone may not satisfy the strictest utility specs.
- **Engineering Interpretation:** Hardware smoothing is **stronger** at microsecond-to-millisecond silicon-level floor enforcement. `watt-osc` is vendor-neutral, works on any exported telemetry, and reduces the required storage/smoothing burden upstream via phase optimization.

## C. Open-Source Monitoring

### 4. CNCF Kepler, NVIDIA DCGM Exporter, Prometheus, Grafana, OpenTelemetry, Slurm
- **Verified Capabilities:** Industry-standard production telemetry stack. Kepler attributes container/pod power via RAPL/hwmon/eBPF; DCGM exports fine-grained NVIDIA GPU metrics; Prometheus/Grafana/OTel provide scalable time-series scraping and alerting; Slurm accounting tracks job-level energy.
- **Publicly Documented Limitations:** Typical Prometheus scrape intervals (**1–15 s**) have a Nyquist limit of **0.033–0.5 Hz**, making 0.5–20 Hz oscillations physically unobservable (aliasing). None include native 0.1–20 Hz harmonic limits, NERC Level 3 readiness scoring, zero-waste phase-stagger solvers, or BESS lifecycle sizing.
- **Engineering Interpretation:** Kepler/DCGM/Prometheus are **far stronger** at live fleet-wide telemetry collection and dashboards. `watt-osc` is designed as a **downstream analytical & optimization engine** that ingests their exports and flags sampling inadequacy (`WOSC-S01`).

## D. Commercial DCIM

### 5. Schneider Electric EcoStruxure IT, Sunbird, Nlyte, FNT, Vertiv
- **Verified Capabilities:** Enterprise 3D digital twins, asset lifecycle management, rack-to-substation power-chain mapping, predictive battery-life alerts, environmental/cooling monitoring, and capacity planning.
- **Publicly Documented Limitations:** Commercial licensing; focused on facility asset/capacity management and static or slow-timescale thresholds rather than ML collective (`AllReduce`/checkpoint) phase scheduling or sub-second FFT harmonic auditing.
- **Engineering Interpretation:** Commercial DCIM is **far stronger** at physical asset inventory, BMS/SCADA integration, and 3D thermal/space management. `watt-osc` bridges the gap between ML job schedules and electrical power-quality constraints.

## E. Power System Simulation Software

### 6. ETAP, DIgSILENT PowerFactory, PSCAD, MATLAB Simulink, OpenDSS, pandapower
- **Verified Capabilities:**
  - **PSCAD:** Gold-standard electromagnetic transient (EMT) microsecond waveform solver for inverters, HVDC, and sub-synchronous resonance (SSR).
  - **DIgSILENT PowerFactory & ETAP:** Full-stack load flow, short circuit, arc flash, protection coordination, RMS stability, and EMT co-simulation.
  - **OpenDSS (EPRI) & pandapower:** Open-source distribution/transmission power-flow and batch Python API engines.
- **Publicly Documented Limitations:** Commercial EMT/RMS tools require expensive licenses and specialized power-systems modeling; none natively ingest ML job schedules, output SLURM/K8s phase-stagger manifests, or run as a zero-dependency GitHub Action / MCP server.
- **Engineering Interpretation:** ETAP, PowerFactory, and PSCAD are **decisively superior** for certified utility interconnection studies, protection relay coordination, arc flash, and microsecond EMT physics. `watt-osc` **does not replace them**; it provides a fast, offline, ML-aware pre-screening and workload-optimization layer upstream of formal EMT studies.

## F. Energy Storage Optimization

### 7. Commercial BESS EMS & Hybrid Supercapacitor Controllers
- **Verified Capabilities:** Real-time inverter dispatch, market arbitrage, SOC balancing, thermal management, and hardware-in-the-loop protection.
- **Publicly Documented Limitations:** Hardware-coupled; rarely co-optimize ML job phase timing alongside storage chemistry selection (LFP vs. LTO vs. Supercapacitor vs. Flywheel vs. Hybrid) to minimize total lifecycle cost (CapEx + degradation replacements).
- **Engineering Interpretation:** Commercial BEMS are **stronger** at real-time inverter control. `watt-osc` provides transparent, physics-constrained pre-procurement sizing and lifecycle cost sensitivity before capital is committed.
