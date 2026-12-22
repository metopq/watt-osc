# BENCHMARKS — 6-Algorithm Optimization Comparison

- **Hardware / Runtime:** Linux 6.12.105+, x86_64, 2 vCPUs, Python 3.11.2, zero external dependencies.
- **Workload:** 8 synchronized periodic AI training jobs (`duration=10.0 s`, `fs=25.0 Hz`, `N=250`), 2 precedence dependency chains (`job_2 >= job_1`, `job_5 >= job_4`), `search_steps=20`, 3 seeds.
- **Timing Note:** Tournament run includes `tracemalloc` overhead; untraced wall times (Stage 11 benchmark) are ~3–6x faster (`spectral_phasor = 9.7 ms`, `simulated_annealing = 31.2 ms`, `coordinate_descent = 65.9 ms`).

| Algorithm | Selection Criterion Strength | Best Use Case |
| :--- | :--- | :--- |
| `simulated_annealing` | **Lowest composite objective (`22.685`)** & fastest full time-domain solver | Default production schedule optimization |
| `spectral_phasor` | **Fastest untraced runtime (`9.7 ms`, 6.79x vs CD)** & `-93.79%` harmonic cut | High-job-count / real-time harmonic screening |
| `robust_minimax` | **Highest peak harmonic cut (`-93.98%`)** + bounded ±80 ms jitter stability | Clusters with straggler / NCCL timing jitter |
| `coordinate_descent` | Deterministic (`std = 0.000`), simple baseline | Deterministic audit regression baseline |
| `genetic_algorithm` | Lowest peak memory (`72.1 KB`) | Constrained-memory exploratory search |
| `differential_evolution` | Deterministic continuous-relaxed exploration | Global multimodal escape check |
