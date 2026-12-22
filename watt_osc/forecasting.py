"""Engine 5 — Predictive Power Intelligence with Mandatory Held-Out Validation.

Implements pure-Python:
  - AR(p) autoregressive forecasting via Yule-Walker / Levinson-Durbin recursion
  - Holt Double Exponential Smoothing
  - 1D Kalman Filter (random-walk + velocity state-space model)
  - CUSUM change-point detector for abrupt load shifts / synchronization onsets

Every model is evaluated strictly on a chronological held-out test split (never in-sample only).
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .models import TraceData


def _fit_ar_yule_walker(series: List[float], order: int = 4) -> Tuple[float, List[float]]:
    n = len(series)
    mean = sum(series) / n
    centered = [x - mean for x in series]
    p = min(order, max(1, n // 4))

    # Autocorrelation r[0..p]
    r = [0.0] * (p + 1)
    for k in range(p + 1):
        r[k] = sum(centered[i] * centered[i - k] for i in range(k, n)) / n

    if r[0] <= 1e-12:
        return mean, [0.0] * p

    # Levinson-Durbin recursion
    phi = [0.0] * (p + 1)
    err = r[0]
    for k in range(1, p + 1):
        num = r[k] - sum(phi[j] * r[k - j] for j in range(1, k))
        kappa = max(-0.99, min(0.99, num / max(1e-12, err)))
        new_phi = list(phi)
        new_phi[k] = kappa
        for j in range(1, k):
            new_phi[j] = phi[j] - kappa * phi[k - j]
        phi = new_phi
        err *= max(1e-6, 1.0 - kappa * kappa)
    return mean, phi[1 : p + 1]


def _predict_ar_one_step(train: List[float], test: List[float], order: int = 4) -> List[float]:
    mean, coeffs = _fit_ar_yule_walker(train, order=order)
    p = len(coeffs)
    history = list(train)
    preds: List[float] = []
    for actual in test:
        yhat = mean + sum(coeffs[k] * (history[-1 - k] - mean) for k in range(p))
        preds.append(yhat)
        history.append(actual)
    return preds


def _predict_holt_one_step(
    train: List[float], test: List[float], alpha: float = 0.45, beta: float = 0.15
) -> List[float]:
    level = train[0]
    trend = (train[1] - train[0]) if len(train) > 1 else 0.0
    for val in train[1:]:
        prev_level = level
        level = alpha * val + (1.0 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1.0 - beta) * trend

    preds: List[float] = []
    for actual in test:
        preds.append(level + trend)
        prev_level = level
        level = alpha * actual + (1.0 - alpha) * (level + trend)
        trend = beta * (level - prev_level) + (1.0 - beta) * trend
    return preds


def _predict_kalman_one_step(
    train: List[float], test: List[float], q_proc: float = 0.5, r_meas: float = 1.0
) -> List[float]:
    x = train[0]
    p_cov = 1.0
    for val in train[1:]:
        p_pred = p_cov + q_proc
        k_gain = p_pred / (p_pred + r_meas)
        x = x + k_gain * (val - x)
        p_cov = (1.0 - k_gain) * p_pred

    preds: List[float] = []
    for actual in test:
        preds.append(x)
        p_pred = p_cov + q_proc
        k_gain = p_pred / (p_pred + r_meas)
        x = x + k_gain * (actual - x)
        p_cov = (1.0 - k_gain) * p_pred
    return preds


def detect_change_points_cusum(
    signal: List[float], threshold_sigma: float = 4.0, drift_sigma: float = 0.5
) -> List[int]:
    """Two-sided CUSUM detector for abrupt load steps or synchronization onsets."""
    n = len(signal)
    if n < 10:
        return []
    mean = sum(signal) / n
    std = math.sqrt(sum((x - mean) ** 2 for x in signal) / n)
    if std <= 1e-9:
        return []
    k = drift_sigma * std
    h = threshold_sigma * std
    pos = 0.0
    neg = 0.0
    cps: List[int] = []
    for i, x in enumerate(signal):
        pos = max(0.0, pos + (x - mean) - k)
        neg = max(0.0, neg - (x - mean) - k)
        if pos > h or neg > h:
            cps.append(i)
            pos = 0.0
            neg = 0.0
    return cps


def _eval_metrics(actual: List[float], pred: List[float]) -> Dict[str, float]:
    n = len(actual)
    errs = [a - p for a, p in zip(actual, pred)]
    mae = sum(abs(e) for e in errs) / n
    rmse = math.sqrt(sum(e * e for e in errs) / n)
    mape = 100.0 * sum(abs(e) / max(1e-6, abs(a)) for e, a in zip(errs, actual)) / n
    # 95% normal prediction interval coverage using residual std
    std_e = rmse
    covered = sum(1 for e in errs if abs(e) <= 1.96 * max(1e-9, std_e))
    return {
        "mae_mw": round(mae, 4),
        "rmse_mw": round(rmse, 4),
        "mape_pct": round(mape, 4),
        "pi95_coverage_pct": round(100.0 * covered / n, 2),
    }


def forecast_power(
    trace: TraceData,
    horizon_steps: int = 10,
    train_ratio: float = 0.80,
    ar_order: int = 6,
) -> Dict[str, object]:
    """Evaluate AR(p), Holt, and 1D Kalman on a held-out split and emit multi-step forecast."""
    p = trace.power_mw
    n = len(p)
    if n < 25:
        raise ValueError("Need at least 25 samples for held-out forecasting validation.")

    split = max(12, min(n - 5, int(round(n * train_ratio))))
    train, test = p[:split], p[split:]

    ar_preds = _predict_ar_one_step(train, test, order=ar_order)
    holt_preds = _predict_holt_one_step(train, test)
    kalman_preds = _predict_kalman_one_step(train, test)

    metrics = {
        "ar_yule_walker": _eval_metrics(test, ar_preds),
        "holt_double_exp": _eval_metrics(test, holt_preds),
        "kalman_1d": _eval_metrics(test, kalman_preds),
    }
    best_model = min(metrics, key=lambda k: metrics[k]["rmse_mw"])

    # Multi-step recursive AR forecast from full trace with uncertainty band
    mean_full, coeffs = _fit_ar_yule_walker(p, order=ar_order)
    order_eff = len(coeffs)
    buf = list(p)
    rmse_best = metrics[best_model]["rmse_mw"]
    horizon_forecast: List[Dict[str, float]] = []
    dt = 1.0 / trace.sample_rate_hz if trace.sample_rate_hz > 0 else 1.0
    t_last = trace.timestamps_s[-1]

    for h in range(1, max(1, horizon_steps) + 1):
        yhat = mean_full + sum(coeffs[k] * (buf[-1 - k] - mean_full) for k in range(order_eff))
        buf.append(yhat)
        sigma_h = rmse_best * math.sqrt(h)
        horizon_forecast.append(
            {
                "step": h,
                "timestamp_s": round(t_last + h * dt, 4),
                "predicted_mw": round(yhat, 4),
                "lower_95_mw": round(yhat - 1.96 * sigma_h, 4),
                "upper_95_mw": round(yhat + 1.96 * sigma_h, 4),
            }
        )

    cps = detect_change_points_cusum(p)
    return {
        "train_samples": len(train),
        "held_out_test_samples": len(test),
        "best_held_out_model": best_model,
        "held_out_metrics": metrics,
        "change_point_count": len(cps),
        "change_point_indices": cps[:20],
        "predicted_peak_mw": round(max(item["predicted_mw"] for item in horizon_forecast), 4),
        "horizon_forecast": horizon_forecast,
    }
