# Stage 1 — Source Register

| Ref ID | Title / Organization | Date | Category | Key Verified Facts Used |
| :--- | :--- | :--- | :--- | :--- |
| S-01 | *AI Data Centers Meet Electrical Grids: A Review of Power Challenges and Coordinated Solutions* (`arXiv:2610.09060v1`, Univ. of Alberta) | Oct 2026 | Academic Review | Dominion 14.7–14.8 Hz oscillations (2022–2023), ERCOT 26 ride-through events >100 MW, July 2024 1.5 GW trip, July 2026 >3 GW PJM/Northern Virginia trip. |
| S-02 | *Power stabilization for AI training datacenters* (Microsoft Azure Compute Blog) | Oct 2025 | Hyperscaler | Time-domain ramp/dynamic specs, 0.1–20 Hz frequency limits, GB200 hardware smoothing (consumes extra energy), hybrid BESS + GPU strategy. |
| S-03 | *Behind the Scenes: GPU Power Smoothing for Large-Scale AI* (Oracle Cloud Infrastructure Blog) | Mar 2026 | Hyperscaler | AET heartbeat (~2.5–5 ms reaction), secondary workload injection in valleys, documented caveat that activity != power. |
| S-04 | *Emerald AI / NVIDIA Case Study & EPRI DCFlex* (`arxiv:2606.25098v1`, `dcflex.epri.com`) | Jun–Sep 2026 | Grid Flexibility | Up to 40% reduction in <1 min, ~30% in 30 s, 10-hour curtailment, non-firm interconnection agreements. |
| S-05 | *NERC Signals Rare Level 3 Alert on Large Loads and Data Centers* (DWT / Danovo Energy) | May–Jul 2026 | Regulatory | Proposed LLWG registration criteria: >=20 MW aggregate load, >=60 kV POI, >=1 MW compute; dynamic fault recording expectations. |
| S-06 | *CNCF Kepler & NVIDIA DCGM Exporter Documentation* | 2025–2026 | OSS Monitoring | Prometheus scraping model, RAPL/hwmon/DCGM metrics. |
| S-07 | *IEEE 519-2022* (IEEE Standards Association) | Aug 2022 | Power Quality Standard | Harmonic control recommended practices and distortion limits at PCC. |
| S-08 | *ETAP, DIgSILENT PowerFactory, PSCAD, OpenDSS, pandapower* (Official docs & AIP Monograph Ch. 5) | 2025–2026 | Power Simulation | EMT microsecond simulation (PSCAD/ETAP eMT), RMS stability/load flow (PowerFactory/ETAP), open-source distribution/transmission (OpenDSS/pandapower). |
