# Stage 15 — Multi-Campus Grid Intelligence & Workload Migration Feasibility

## Objective
Evaluate when shifting AI workloads across geographically distributed campuses (`watt_osc/multi_campus.py`) improves economics, grid stability, and carbon intensity—and when WAN transfer overhead, latency, or transmission constraints make migration counterproductive.

## Physical & Network Constraints Modeled
For every candidate target campus $c$ relative to origin $o$:
1. **Latency / Coupling Gate:** Rejects migration if $\text{RTT}_{o \to c} > \text{RTT}_{\max}$ (critical for tightly-coupled synchronous jobs).
2. **WAN Transfer + Deadline Gate:** Computes $t_{\text{xfer}} = \frac{\text{dataset\_TB} \times 8000}{\text{BW}_{\text{Gbps}} \times 3600}$ and rejects if $t_{\text{xfer}} + t_{\text{run}} > t_{\text{deadline}}$.
3. **Capacity Gates:** Enforces GPU availability, substation headroom (MW), and transmission limits (MW).
4. **Net Economic Gate:** Accounts for nodal electricity price, WAN egress fees (\$/GB), and WAN transfer energy; rejects migration whenever total migrated cost $\ge$ local cost.

## Verified Controlled Experiment (`tests/test_stage15_multi_campus.py`)
- **Campuses:** `pjm-nova` (\$95/MWh, 380 gCO2/kWh) vs. `ercot-west` (\$28/MWh, 120 gCO2/kWh, 80 MW renewable surplus, 100 Gbps WAN, 42 ms RTT).
- **Result 1 (`batch-pretrain-1`: 40 MW, 24 h, 5 TB, 30 h deadline):** **Migrated to `ercot-west`** (0.111 h transfer, \$50 egress, net savings **>\$64,000** and **249.6 tCO2e** avoided).
- **Result 2 (`sync-heavy-2`: 30 MW, 10 h, 500 TB, 12 h deadline, 10 ms max RTT):** **Kept local on `pjm-nova`** (rejected `ercot-west` due to `rtt_exceeded(42.0ms>10.0ms)` and `deadline_violated(transfer+run=21.11h>12.0h)`).
- **Engineering Conclusion:** Geographic migration is high-value for checkpoint-light, deadline-flexible batch training during regional price/renewable spreads, and **infeasible or counterproductive** for latency-sensitive or multi-hundred-TB data-gravity workloads.
