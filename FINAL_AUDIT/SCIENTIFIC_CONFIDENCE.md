# Scientific Confidence & Claim Classification Matrix (v2.3.0)

Every major claim in `RESEARCH/CLAIM_VERIFICATION_DB.json` is audited by `watt_osc/scientific_audit.py`:

| Class | Meaning | Count | Verified Claims |
| :---: | :--- | :---: | :--- |
| **A** | Mathematically Proven | 2 | Periodic circular-shift exact energy conservation (`CLM-01`); Complex polygon/triangle-inequality harmonic cancellation lower bound (`CLM-11`). |
| **B** | Numerically Verified | 4 | Welch PSD agreement with `scipy.signal.welch` to machine precision (`CLM-02`); Parseval AC RMS identity (`CLM-03`); BESS hard C-rate ceiling & steady-state anchor (`CLM-04`); Adversarial numerical stability across overflow/NaN/DAG cycles (`CLM-05`). |
| **C** | Experimentally Demonstrated (Live Hardware) | 0 | None claimed — no live substation hardware testbed executed. |
| **D** | Simulation-Supported | 4 | Multi-job phase desynchronization AC RMS & harmonic reduction (`CLM-06`); Sparse-harmonic phasor `4.78x` speedup (`CLM-07`); Robust minimax worst-case jitter bounding (`CLM-08`); Multi-campus carbon/tariff/RTT migration gating (`CLM-09`). |
| **E** | Theoretical Proposal | 0 | No unimplemented theoretical claims left in production code. |
| **F** | Unverified / Open Gap | 1 | Live `>= 50 Hz` AI-campus DFR + GPU telemetry field validation (`CLM-10`). |
