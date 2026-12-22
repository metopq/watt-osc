# Stage 3 — Mathematical Foundations

All equations below are verified against the v2.0.0 implementation and use GitHub-safe MathJax macros (zero `\operatorname`).

## 1. Time-Domain Stability (`watt_osc/time_domain.py`)
- **Mean & RMS:**
  $$\mu_P = \frac{1}{N} \sum_{i=0}^{N-1} P_i, \qquad P_{\text{rms}} = \sqrt{\frac{1}{N} \sum_{i=0}^{N-1} P_i^2}, \qquad \text{CF} = \frac{\max_i P_i}{P_{\text{rms}}}$$
- **Exact AC RMS (Fixes Stage 0 F-01):**
  $$\sigma_{\text{AC}} = \sqrt{\frac{1}{N} \sum_{i=0}^{N-1} (P_i - \mu_P)^2}$$
- **Instantaneous & Rolling-Window Ramp Rate:**
  $$R_{\max} = \max_{1 \le i < N} \left| \frac{P_i - P_{i-1}}{t_i - t_{i-1}} \right|, \qquad R_{W} = \max_{t_i - t_j \approx W} \left| \frac{P_i - P_j}{t_i - t_j} \right|$$

## 2. Spectral Intelligence (`watt_osc/spectral.py`)
- **Periodic (DFT-Even) Hann Window (Fixes Stage 0 F-02):**
  $$w[n] = \frac{1}{2}\left(1 - \cos\left(\frac{2\pi n}{N}\right)\right), \qquad U = \sum_{n=0}^{N-1} w[n]^2$$
- **Welch Averaged Periodogram (50% overlap, one-sided):**
  $$S_{xx}[k] = \frac{1}{K} \sum_{m=0}^{K-1} \frac{c_k \, |X_m[k]|^2}{f_s \, U}, \qquad c_k = \begin{cases} 1 & k \in \{0, N_{\text{seg}}/2\} \\ 2 & 0 < k < N_{\text{seg}}/2 \end{cases}$$
- **Parseval Band RMS:**
  $$P_{\text{band,rms}} = \sqrt{\int_{f_{\text{low}}}^{f_{\text{high}}} S_{xx}(f)\,df}$$
- **Normalized Spectral Entropy ($H_s \in [0, 1]$):**
  $$p_k = \frac{S_{xx}[k]}{\sum_j S_{xx}[j]}, \qquad H_s = -\frac{1}{\ln M} \sum_{k=1}^{M} p_k \ln p_k$$
- **Haar DWT Multiresolution Energy:**
  $$a_j[i] = \frac{a_{j-1}[2i] + a_{j-1}[2i+1]}{\sqrt{2}}, \qquad d_j[i] = \frac{a_{j-1}[2i] - a_{j-1}[2i+1]}{\sqrt{2}}$$

## 3. Grid Voltage Sensitivity (`watt_osc/grid_physics.py`)
- **Short-Circuit Ratio & X/R-Aware Voltage Swing:**
  $$\text{SCR} = \frac{S_{\text{sc}}}{P_{\text{peak}}}, \qquad \frac{\Delta V}{V} \approx \frac{\Delta P \cos\theta_Z + \Delta Q \sin\theta_Z}{S_{\text{sc}}}, \qquad \theta_Z = \arctan(X/R)$$
- **Assumptions & Limitations:** Linearized sensitivity around nominal voltage; does not replace nonlinear AC power-flow or EMT transient simulation.

## 4. Constrained Phase Optimization (`watt_osc/stagger.py`)
$$J(\mathbf{s}) = \sigma_{\text{AC}}(\mathbf{s}) + 0.35 \cdot \text{Range}(\mathbf{s}) + 0.05 \cdot \max_t \left|\frac{dP_{\text{tot}}}{dt}\right| + 0.02 \cdot D(\mathbf{s}) + \lambda \max(0, P_{\text{peak}}(\mathbf{s}) - P_{\text{cap}})$$
Under `periodic=True`, circular permutation guarantees exact energy conservation: $\sum_n P_{\text{tot}}(n; \mathbf{s}) \equiv \sum_n P_{\text{tot}}(n; \mathbf{0})$.

## 5. Physically Constrained Storage & 10-Year TCO (`watt_osc/bess.py`)
- **C-Rate Ceiling Enforcement (Fixes Stage 0 F-03):**
  $$E_{\text{nameplate}} = \max\!\left(\frac{E_{\text{usable}}}{\text{DoD}}, \; \frac{P_{\text{rated}}}{C_{\max}}\right)$$
- **10-Year NPV Lifecycle TCO:**
  $$\text{TCO}_{10} = \text{CapEx} + (\text{OpEx}_{\text{yr}} + \text{Loss}_{\text{yr}}) \cdot \frac{1 - (1+r)^{-10}}{r} + \sum_{k=1}^{R} \frac{0.65 \cdot \text{CapEx}}{(1+r)^{k L_{\text{eff}}}}$$
