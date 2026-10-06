"""Tests for the trained cattle-gate maths (pure numpy, no torch / Django models)."""
import os
import tempfile

import numpy as np
from django.test import SimpleTestCase

from . import cattle_gate_core as core


def synthetic(n_per_class=400, seed=0, shift=1.0):
    """Two overlapping Gaussian blobs in 1280-d standing in for cattle / non-cattle features."""
    rng = np.random.default_rng(seed)
    d = core.FEATURE_DIM
    mu = np.zeros(d); mu[:20] = shift
    pos = rng.normal(mu, 1.0, (n_per_class, d)).astype(np.float32)
    neg = rng.normal(-mu, 1.0, (n_per_class, d)).astype(np.float32)
    return np.concatenate([pos, neg]), np.array([1] * n_per_class + [0] * n_per_class)


class CattleGateCoreTests(SimpleTestCase):
    def test_trained_head_generalises_to_held_out_data(self):
        Xtr, ytr = synthetic(seed=0); Xte, yte = synthetic(seed=1)
        mean, std = core.fit_standardizer(Xtr)
        w, b = core.train_logreg((Xtr - mean) / std, ytr)
        p = core.predict_prob((Xte - mean) / std, w, b)
        self.assertGreater(((p >= 0.5) == yte).mean(), 0.97)

    def test_threshold_keeps_target_share_of_cattle_and_never_exceeds_half(self):
        rng = np.random.default_rng(0)
        probs = np.concatenate([rng.beta(8, 1.5, 1000), rng.beta(1.5, 8, 1000)])
        labels = np.array([1] * 1000 + [0] * 1000)
        thr, stats = core.calibrate_threshold(probs, labels, 0.99)
        self.assertLessEqual(thr, 0.5)
        self.assertGreaterEqual(stats["cattle_recall"], 0.99)

    def test_class_weights_stop_a_small_negative_set_being_ignored(self):
        rng = np.random.default_rng(0); d = core.FEATURE_DIM
        mu = np.zeros(d); mu[:20] = 1.0
        X = np.concatenate([rng.normal(mu, 1, (900, d)), rng.normal(-mu, 1, (60, d))]).astype(np.float32)
        y = np.array([1] * 900 + [0] * 60)
        mean, std = core.fit_standardizer(X)
        w, b = core.train_logreg((X - mean) / std, y)
        Xneg = rng.normal(-mu, 1, (300, d)).astype(np.float32)
        self.assertLess((core.predict_prob((Xneg - mean) / std, w, b) >= 0.5).mean(), 0.05)

    def test_save_load_roundtrip_and_view_averaging(self):
        X, y = synthetic(100)
        mean, std = core.fit_standardizer(X)
        w, b = core.train_logreg((X - mean) / std, y)
        path = os.path.join(tempfile.mkdtemp(), "g.npz")
        core.save_model(path, w, b, mean, std, 0.4, {"x": 1})
        g = core.CattleGateModel(path)
        self.assertAlmostEqual(g.threshold, 0.4, places=5)
        cow = X[:3]                                   # 3 "views" of one cattle photo
        notcow = X[-3:]
        self.assertTrue(g.decide(cow)[0])
        self.assertFalse(g.decide(notcow)[0])

    def test_wrong_shape_weights_are_rejected_at_load(self):
        path = os.path.join(tempfile.mkdtemp(), "bad.npz")
        core.save_model(path, np.zeros(10, np.float32), 0.0, np.zeros(10, np.float32), np.ones(10, np.float32), 0.5, {})
        with self.assertRaises(ValueError):
            core.CattleGateModel(path)
