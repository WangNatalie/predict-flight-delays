"""Precision, recall, F1, PR-AUC, ROC-AUC, Brier score, calibration bins, and risk-tier tables."""

import numpy as np
from sklearn.metrics import (average_precision_score, brier_score_loss, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score)


def best_f1_threshold(y: np.ndarray, p: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(y, p)
    f1 = 2 * precision * recall / np.clip(precision + recall, 1e-12, None)
    return float(thresholds[np.argmax(f1[:-1])])


def summary(y: np.ndarray, p: np.ndarray, threshold: float) -> dict:
    flag = p >= threshold
    return {
        "pr_auc": average_precision_score(y, p),
        "roc_auc": roc_auc_score(y, p),
        "brier": brier_score_loss(y, p),
        "threshold": threshold,
        "precision": precision_score(y, flag, zero_division=0),
        "recall": recall_score(y, flag),
        "f1": f1_score(y, flag),
    }


def tier_table(y: np.ndarray, p: np.ndarray, medium: float, high: float) -> dict:
    tiers = np.where(p >= high, "High", np.where(p >= medium, "Medium", "Low"))
    return {
        t: {"share": float((tiers == t).mean()), "delay_rate": float(y[tiers == t].mean()) if (tiers == t).any() else None}
        for t in ["Low", "Medium", "High"]
    }


def calibration_bins(y: np.ndarray, p: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    return [
        {"bin": f"{edges[b]:.1f}-{edges[b + 1]:.1f}", "n": int((idx == b).sum()),
         "predicted": float(p[idx == b].mean()), "actual": float(y[idx == b].mean())}
        for b in range(bins) if (idx == b).any()
    ]
