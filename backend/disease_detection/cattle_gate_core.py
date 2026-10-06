"""
Trained "is this a cow?" gate — the permanent fix for non-cattle photos
reaching the disease model.

WHY A TRAINED GATE
------------------
The disease model only knows Healthy / LSD / FMD, so it answers
confidently for ANY photo (measured: goat -> Healthy 99.99%, human feet ->
FMD 99.93%). The hand-written ImageNet rules in species_gate.py can't fully
fix that — a goat and a cow's hoof close-up both look like "dog" to
ImageNet — so the lasting fix is to LEARN the boundary from real data:

    positives : the project's own cattle photos (healthy / LSD / FMD,
                including lesion close-ups, mouths, hooves)
    negatives : goats, sheep, camels, horses, dogs, people, body parts,
                objects, empty scenes ...

It is a tiny logistic-regression head (1280 weights) on the same frozen,
ImageNet-pretrained MobileNetV2 features the disease model already uses,
so it trains in minutes on CPU and does not touch the validated disease
model. The decision threshold is chosen on a validation split so that
>= TARGET_CATTLE_RECALL of real cattle photos pass (a screening tool that
rejects real cows is useless) and the report states how many held-out
non-cattle photos still get through at that threshold.

This module is pure numpy (no torch / Django) so the maths is unit-tested
independently of the heavy stack.
"""
import json
import os

import numpy as np

FEATURE_DIM = 1280
TARGET_CATTLE_RECALL = 0.995


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def fit_standardizer(X):
    mean = X.mean(axis=0)
    std = X.std(axis=0)
    std[std < 1e-6] = 1.0
    return mean.astype(np.float32), std.astype(np.float32)


def train_logreg(X, y, l2=1e-2, iters=400, lr=0.05, seed=0):
    """
    L2-regularised logistic regression by full-batch Adam, with class
    weights so a small negative set isn't drowned by a big cattle set.
    X: (n, d) standardised features. y: (n,) in {0,1} (1 = cattle).
    Returns (w, b).
    """
    rng = np.random.default_rng(seed)
    n, d = X.shape
    w = rng.normal(0, 0.01, d).astype(np.float64)
    b = 0.0
    pos = max(1, int(y.sum()))
    neg = max(1, int(n - y.sum()))
    sw = np.where(y == 1, n / (2.0 * pos), n / (2.0 * neg))
    mw = vw = np.zeros(d); mb = vb = 0.0
    b1, b2, eps = 0.9, 0.999, 1e-8
    Xd = X.astype(np.float64)
    for t in range(1, iters + 1):
        p = sigmoid(Xd @ w + b)
        err = (p - y) * sw
        gw = Xd.T @ err / n + l2 * w
        gb = err.sum() / n
        mw = b1 * mw + (1 - b1) * gw; vw = b2 * vw + (1 - b2) * gw * gw
        mb = b1 * mb + (1 - b1) * gb; vb = b2 * vb + (1 - b2) * gb * gb
        w -= lr * (mw / (1 - b1 ** t)) / (np.sqrt(vw / (1 - b2 ** t)) + eps)
        b -= lr * (mb / (1 - b1 ** t)) / (np.sqrt(vb / (1 - b2 ** t)) + eps)
    return w.astype(np.float32), float(b)


def predict_prob(X_std, w, b):
    return sigmoid(X_std @ w + b)


def calibrate_threshold(val_probs, val_labels, target_recall=TARGET_CATTLE_RECALL):
    """
    Largest threshold that still lets >= target_recall of the real cattle
    validation photos through (never above 0.5 — a gate shouldn't demand
    MORE than 'more likely cattle than not'). Returns (threshold, stats).
    """
    cattle = np.sort(val_probs[val_labels == 1])
    if len(cattle) == 0:
        raise ValueError("no cattle photos in validation split")
    k = int(np.floor((1.0 - target_recall) * len(cattle)))
    thr = float(min(cattle[k], 0.5))
    return thr, summarize(val_probs, val_labels, thr)


def summarize(probs, labels, thr):
    pred = probs >= thr
    cattle = labels == 1
    return {
        "threshold": round(float(thr), 5),
        "cattle_recall": round(float(pred[cattle].mean()), 5) if cattle.any() else None,
        "non_cattle_false_accept_rate": round(float(pred[~cattle].mean()), 5) if (~cattle).any() else None,
        "n_cattle": int(cattle.sum()),
        "n_non_cattle": int((~cattle).sum()),
    }


def save_model(path, w, b, mean, std, threshold, report):
    np.savez(path, w=w, b=np.float32(b), mean=mean, std=std,
             threshold=np.float32(threshold), report=json.dumps(report))


class CattleGateModel:
    """Loaded runtime model: features (n, 1280) -> cattle probability (n,)."""

    def __init__(self, path):
        z = np.load(path, allow_pickle=False)
        self.w, self.b = z["w"], float(z["b"])
        self.mean, self.std = z["mean"], z["std"]
        self.threshold = float(z["threshold"])
        self.report = json.loads(str(z["report"]))
        if self.w.shape != (FEATURE_DIM,):
            raise ValueError(f"cattle gate weights have shape {self.w.shape}, expected ({FEATURE_DIM},)")

    def prob(self, feats):
        return predict_prob((np.asarray(feats, dtype=np.float32) - self.mean) / self.std, self.w, self.b)

    def decide(self, view_feats):
        """view_feats: (n_views, 1280) for ONE photo. Mean probability over
        views (whole / mirrored / centre crop) vs the calibrated threshold."""
        p = float(np.mean(self.prob(view_feats)))
        return p >= self.threshold, p


def default_model_path():
    return os.path.join(os.path.dirname(__file__), "model_data", "torch_v1", "cattle_gate_v1.npz")
