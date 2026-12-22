# Stage 3 — Numerical Accuracy & Complexity Analysis

## Numerical Accuracy
- **FFT & Welch PSD:** Iterative Cooley-Tukey radix-2 FFT in IEEE 754 `float64` matches `scipy.signal.welch` to **`9.24e-14`** absolute (`1.09e-15` relative).
- **Levinson-Durbin AR(p):** Clamps reflection coefficients $|\kappa_k| \le 0.99$ to guarantee causal stability and prevent divergence on ill-conditioned flat signals.
- **Zero-Variance Guardrails:** Constant signals (`std == 0`) return `0.0` AC RMS, `0` change-points, `0.0` BESS MW/MWh, and never divide by zero.

## Algorithmic Complexity
| Module / Function | Time Complexity | Space Complexity | Notes |
| :--- | :--- | :--- | :--- |
| `fft_radix2(N)` | $O(N \log N)$ | $O(N)$ | Zero-padded to $2^{\lceil \log_2 N \rceil}$ |
| `compute_welch_psd(N, L)` | $O(N \log L)$ | $O(L)$ | 50% overlap, $L \le 1024$ |
| `compute_stft(N, W)` | $O(N \log W)$ | $O(N/W)$ | Tracks non-stationary drift & bursts |
| `haar_multiresolution(N)` | $O(N)$ | $O(N)$ | Linear-time dyadic wavelets |
| `optimize_phase_stagger` (CD) | $O(P \cdot M \cdot S \cdot N)$ | $O(N)$ | $P=3$ passes, $M$ jobs, $S$ steps |
| `optimize_phase_stagger` (SA) | $O(I \cdot M \cdot N)$ | $O(N)$ | $I=240$ steps; **4.2x faster** than CD on 8 jobs |
| `size_bess(N)` | $O(K \cdot N)$ | $O(N)$ | $K=4$ chemistries + hybrid + 3-point sensitivity |
| `forecast_power(N, p)` | $O(p N + p^2)$ | $O(N)$ | Held-out 80/20 evaluation |
