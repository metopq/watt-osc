# Reproducible End-to-End Demonstration Walkthrough (Simulated Data)

*Provenance Note: Both example datasets (`examples/dominion_class_14_7hz.csv` and `examples/synced_4job_cluster.json`) are synthetic/simulated traces included for deterministic offline reproducibility.*

```bash
# 1. Validate telemetry quality
python3 -m watt_osc validate examples/dominion_class_14_7hz.csv --format json

# 2. Audit 0.01-20 Hz oscillations & export SARIF 2.1.0
python3 -m watt_osc analyze examples/dominion_class_14_7hz.csv --format sarif --output dominion.sarif --fail-on none

# 3. Detect multi-job GPU synchronization risk
python3 -m watt_osc sync-risk examples/synced_4job_cluster.json --format text

# 4. Run constrained phase desynchronization & emit Kubernetes manifests
python3 -m watt_osc stagger examples/synced_4job_cluster.json --method auto --format json --output stagger.json
python3 -m watt_osc emit-patch examples/synced_4job_cluster.json --format k8s --output k8s-stagger.yaml

# 5. Compare mitigation economics & size physically constrained BESS
python3 -m watt_osc compare-mitigations examples/synced_4job_cluster.json --format text
python3 -m watt_osc bess-size examples/dominion_class_14_7hz.csv --format text

# 6. Run the 6-solver constraint-gated tournament & scientific self-audit
python3 -m watt_osc tournament examples/synced_4job_cluster.json --format text
python3 -m watt_osc audit --format text
```
