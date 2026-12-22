# Honest Competitive Scorecard (WATT-OSC v2.3.0 vs Publicly Documented Platforms)

*Note: Competitor capabilities are evaluated strictly from public documentation and technical literature. Proprietary closed-source software was not benchmarked via private binaries.*

| Platform | Primary Domain | Where Competitor Is Superior | Where WATT-OSC v2.3.0 Differentiates |
| :--- | :--- | :--- | :--- |
| **ETAP / PSCAD / DIgSILENT PowerFactory** | Utility EMT & protection engineering | Full 3-phase EMT/RMS transient simulation, protection relay coordination, utility-certified interconnection filings. | Zero-dependency open-source (MIT) CI/CLI/MCP workflow, AI GPU workload phase desynchronization, automated SARIF & SLURM/K8s manifests. |
| **Emerald AI / Oracle OCI / Microsoft** | Live hyperscaler grid-interactive load management | Production closed-loop utility integration, live cluster telemetry, contractual demand-response dispatch. | Transparent, inspectable, vendor-neutral open-source algorithms (polygon lower bound, 6-solver tournament, causal energy accounting). |
| **NVIDIA DCGM / CNCF Kepler / Prometheus** | IT & GPU power telemetry scraping | Native kernel/NVML/eBPF hardware instrumentation and fleet-scale time-series storage. | Sub-second (`>= 50 Hz`) spectral analysis (`0.1–20 Hz` modes invisible to 1 Hz IT scraping), BESS C-rate/TCO sizing, and workload phase cancellation. |
| **Schneider Electric / Vertiv** | Physical UPS, switchgear & DCIM hardware | Physical power delivery hardware, UL-listed switchgear, facility-wide BMS/EPMS deployment. | Software-first pre-hardware phase desynchronization that quantifies exact residual BESS/supercap sizing before CapEx commitment. |
