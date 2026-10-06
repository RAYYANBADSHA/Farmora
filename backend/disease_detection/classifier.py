"""
Disease classifier provider abstraction — same pattern as vet/video.py.

UPDATE — a real deep-learning model is now shipped (torch_v1). It's a
MobileNetV2 (ImageNet-pretrained backbone, from the pytorchcv project —
see vendor/pytorchcv_min/NOTICE.md — fine-tuned on this project's own
curated Healthy/LSD/FMD dataset). See
disease_detection/model_data/torch_v1/training_report.json for the full
methodology and numbers; the short version, on a held-out test set the
model never influenced in any way (not training, not validation, not
threshold selection):

    Accuracy: 95.35%    Macro F1: 0.951
    Per-class F1 — healthy: 0.954   lsd: 0.957   fmd: 0.942
    FMD recall: 97.0% (the metric that matters most for a screening
    tool — missing a genuinely sick animal is the costly error)

This replaces the earlier engineered-features (color histogram / LBP /
GLCM + Gradient Boosting) classifier, which is kept below as
LegacyFeatureDiseaseClassifier purely as a documented fallback path and
for the tests that pin its behavior — it is no longer the default and
should not be relied on for new deployments.

WHY A SEPARATE MODEL FILE FORMAT (.pt, not .joblib) — torch state dicts
aren't joblib/pickle-compatible with the sklearn stack the rest of this
app's AI modules use (pricing, fraud detection), and critically: the
version of numpy that a modern sklearn/scipy/opencv stack needs and the
version this torch build was validated against can conflict in ways that
are environment-specific (this bit us during training — see
docs/DISEASE_MODEL_TRAINING.md). If `pip install torch` on your actual
deployment target pulls a numpy2-compatible build (expected on a normal
host with full internet access — our training sandbox's restrictions
were not a real-world deployment constraint), this is a non-issue and
torch imports normally alongside everything else in requirements.txt.
The species scope guard (cattle only) lives in listings/health_screening.py,
not here — this module doesn't know what a Listing is.

To retrain: see docs/DISEASE_MODEL_TRAINING.md for the full, reproducible
pipeline (dataset provenance, dedup methodology, training script).
"""

import os
import threading

from django.conf import settings

TORCH_MODEL_DIR = os.path.join(os.path.dirname(__file__), "model_data", "torch_v1")
TORCH_MODEL_PATH = os.path.join(TORCH_MODEL_DIR, "mobilenetv2_disease_v1.pt")
CLASS_TO_RESULT = {"healthy": "HEALTHY", "lsd": "LSD", "fmd": "FMD"}


class DiseaseClassifier:
    def predict(self, image_path: str) -> dict:
        raise NotImplementedError


class StubDiseaseClassifier(DiseaseClassifier):
    def predict(self, image_path: str) -> dict:
        return {
            "result": "INCONCLUSIVE",
            "confidence": 0.0,
            "probabilities": {"HEALTHY": 0.0, "LSD": 0.0, "FMD": 0.0},
            "model_version": "stub",
            "is_stub": True,
        }


def crop_letterbox(image):
    """
    Some source images (screenshots pulled from phones/web) have solid
    black bars padding the actual photo — a real pattern found in the
    FMD dataset (40 of 41 "Screenshot"-named images were exactly
    1600x720 or 720x1600 with black bars top/bottom or left/right).
    Left uncropped, those bars would dominate the color histogram and
    edge-density features with a signal that has nothing to do with the
    animal — the model would partly learn "has black bars" instead of
    "has visible lesions". Detects and removes near-black rows/columns
    from each edge; a no-op on any image that doesn't have this issue.
    """
    import cv2
    import numpy as np

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    threshold = 15  # near-black
    row_means = gray.mean(axis=1)
    col_means = gray.mean(axis=0)

    top = 0
    while top < len(row_means) // 2 and row_means[top] < threshold:
        top += 1
    bottom = len(row_means)
    while bottom > len(row_means) // 2 and row_means[bottom - 1] < threshold:
        bottom -= 1
    left = 0
    while left < len(col_means) // 2 and col_means[left] < threshold:
        left += 1
    right = len(col_means)
    while right > len(col_means) // 2 and col_means[right - 1] < threshold:
        right -= 1

    cropped = image[top:bottom, left:right]
    # Guard against over-cropping a legitimately dark photo down to nothing
    if cropped.shape[0] < 20 or cropped.shape[1] < 20:
        return image
    return cropped


def extract_features_from_array(image):
    """The actual feature computation, given an already-loaded BGR image
    array. Split out from extract_features() so training-time
    augmentation (see train_disease_model.py) can run flips/rotations/
    brightness jitter in memory and feed the result straight through the
    same feature logic, without writing each augmented variant to disk
    first."""
    import cv2
    import numpy as np
    from skimage.feature import local_binary_pattern, graycomatrix, graycoprops

    image = crop_letterbox(image)
    image = cv2.resize(image, (224, 224))
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    # Color: HSV histograms — skin discoloration/lesions shift color
    # distribution away from a healthy coat's typical range.
    hist_h = cv2.calcHist([hsv], [0], None, [32], [0, 180]).flatten()
    hist_s = cv2.calcHist([hsv], [1], None, [32], [0, 256]).flatten()
    hist_v = cv2.calcHist([hsv], [2], None, [32], [0, 256]).flatten()
    color_features = np.concatenate([hist_h, hist_s, hist_v])
    color_features = color_features / (color_features.sum() + 1e-8)

    # Texture (local): Local Binary Pattern — captures the raised,
    # nodular skin texture LSD produces, distinct from a healthy coat's
    # smoother texture pattern.
    lbp = local_binary_pattern(gray, P=24, R=3, method="uniform")
    lbp_hist, _ = np.histogram(lbp, bins=26, range=(0, 26), density=True)

    # Texture (global/statistical): Gray-Level Co-occurrence Matrix —
    # a standard, literature-backed feature set for skin lesion
    # classification predating deep learning (used in real dermatology
    # CV research). Complements LBP: LBP captures local micro-texture
    # patterns, GLCM captures broader statistical texture properties
    # (how contrasty/uniform/correlated neighboring pixels are), which
    # LSD's rough, uneven nodular skin and FMD's blistered tissue both
    # affect differently than a healthy, uniform coat.
    gray_quantized = (gray // 8).astype(np.uint8)  # 32 levels — GLCM is
    # normally computed at reduced gray-levels; it's both much faster
    # and, per the standard texture-analysis literature, typically more
    # robust than a full 256-level matrix, which is mostly noise at that
    # resolution.
    glcm = graycomatrix(
        gray_quantized, distances=[1, 3], angles=[0, np.pi / 4, np.pi / 2, 3 * np.pi / 4],
        levels=32, symmetric=True, normed=True,
    )
    glcm_features = np.array([
        graycoprops(glcm, "contrast").mean(),
        graycoprops(glcm, "homogeneity").mean(),
        graycoprops(glcm, "energy").mean(),
        graycoprops(glcm, "correlation").mean(),
        graycoprops(glcm, "dissimilarity").mean(),
    ])

    # Edges: FMD lesions (mouth/hoof blistering) tend to produce sharper
    # local contrast boundaries than a healthy animal's coat.
    edges = cv2.Canny(gray, 100, 200)
    edge_density = np.array([edges.mean() / 255.0])

    return np.concatenate([color_features, lbp_hist, glcm_features, edge_density])


def extract_features(image_path: str):
    """Shared by both training and inference — MUST stay identical
    between the two, or a trained model's weights won't mean what the
    training script thinks they mean. See train_disease_model.py, which
    imports this same function rather than reimplementing it."""
    import cv2

    image = cv2.imread(image_path)
    if image is None:
        raise ValueError(f"Could not read image: {image_path}")
    return extract_features_from_array(image)


class LegacyFeatureDiseaseClassifier(DiseaseClassifier):
    """The original engineered-features (color histogram / LBP / GLCM +
    Gradient Boosting) classifier. No longer the default — see the
    module docstring — but kept for the .joblib model-loading path and
    the tests that pin this behavior."""

    def __init__(self, model_path: str):
        import joblib
        bundle = joblib.load(model_path)
        self.classes = bundle["classes"]
        self.model = bundle["model"]
        self.model_version = bundle["model_version"]

    def predict(self, image_path: str) -> dict:
        features = extract_features(image_path).reshape(1, -1)
        probabilities = self.model.predict_proba(features)[0]
        probs_by_class = dict(zip(self.classes, probabilities.tolist()))
        top_class = max(probs_by_class, key=probs_by_class.get)
        confidence = probs_by_class[top_class] * 100

        # Below this, the model isn't confident enough to hand someone a
        # verdict — INCONCLUSIVE + "consult a vet" is the honest answer,
        # not just the top class regardless of how close the runner-up was.
        result = top_class if confidence >= 60 else "INCONCLUSIVE"

        return {
            "result": result,
            "confidence": round(confidence, 2),
            "probabilities": {k: round(v * 100, 2) for k, v in probs_by_class.items()},
            "model_version": self.model_version,
            "is_stub": False,
        }


# Backwards-compatible alias — earlier code/tests may still import this name.
TrainedDiseaseClassifier = LegacyFeatureDiseaseClassifier


class TorchDiseaseClassifier(DiseaseClassifier):
    """
    The current default (see module docstring for validated accuracy).
    MobileNetV2 (pytorchcv architecture, vendored — see
    vendor/pytorchcv_min/), fine-tuned head + last stage, ImageNet
    backbone otherwise frozen.

    Confidence threshold (0.70) was chosen on a held-out VALIDATION set
    only — never the test set — by picking the lowest threshold at which
    accuracy on kept (above-threshold) predictions reached 97%. See
    training_report.json for the full calibration table. Below this
    threshold, the result is INCONCLUSIVE rather than the top class,
    same honesty principle as the legacy classifier's own cutoff.

    torch is imported lazily inside __init__, not at module level — this
    file is imported by Django at startup (via get_disease_classifier
    being called from views.py), and a host where torch isn't installed
    (or is mid-deploy) should still be able to import this module and
    fall back to the stub, not crash on import.
    """

    CONFIDENCE_THRESHOLD = 0.70

    def __init__(self, model_path: str):
        import torch
        import torch.nn as nn
        from .vendor.pytorchcv_min.mobilenetv2 import mobilenetv2_w1

        # weights_only=True: our checkpoint only contains tensors, a list
        # of class-name strings, an int, and a float — nothing that needs
        # full unpickling. This is also the security-recommended setting
        # (torch.load with weights_only=False can execute arbitrary code
        # if the file were ever tampered with) and avoids the
        # FutureWarning newer torch versions emit otherwise.
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
        self.classes = checkpoint["classes"]  # ["healthy", "lsd", "fmd"] — index order matters
        self.resolution = checkpoint["res"]
        self.model_version = f"mobilenetv2-torch-v1 (val_macro_f1={checkpoint.get('val_macro_f1', 'unknown')})"

        model = mobilenetv2_w1(pretrained=False)
        model.output = nn.Conv2d(1280, len(self.classes), kernel_size=1, bias=True)
        model.features.final_pool = nn.AdaptiveAvgPool2d(1)
        model.load_state_dict(checkpoint["model_state"], strict=True)
        model.eval()

        self._torch = torch
        self._model = model
        self._imagenet_mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        self._imagenet_std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
        # Model objects aren't documented thread-safe for concurrent forward
        # passes from multiple request threads at once (Django's dev/
        # production servers are typically multi-threaded); a plain lock is
        # cheap insurance against a rare, hard-to-reproduce race for what is
        # a low-QPS endpoint (a livestock listing photo check), not a
        # performance-critical hot path.
        self._lock = threading.Lock()

    def _load_tensor(self, image_path: str):
        from PIL import Image
        import numpy as np

        im = Image.open(image_path).convert("RGB").resize(
            (self.resolution, self.resolution), Image.BILINEAR
        )
        arr = np.asarray(im, dtype=np.float32) / 255.0
        t = self._torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
        t = (t - self._imagenet_mean) / self._imagenet_std
        return t

    def predict(self, image_path: str) -> dict:
        x = self._load_tensor(image_path)
        with self._lock:
            with self._torch.no_grad():
                logits = self._model(x).flatten(1)
                probs = self._torch.softmax(logits, dim=1)[0]

        probs_by_class = {self.classes[i]: probs[i].item() for i in range(len(self.classes))}
        top_class = max(probs_by_class, key=probs_by_class.get)
        confidence = probs_by_class[top_class]

        result = CLASS_TO_RESULT[top_class] if confidence >= self.CONFIDENCE_THRESHOLD else "INCONCLUSIVE"

        return {
            "result": result,
            "confidence": round(confidence * 100, 2),
            "probabilities": {
                CLASS_TO_RESULT[k]: round(v * 100, 2) for k, v in probs_by_class.items()
            },
            "model_version": self.model_version,
            "is_stub": False,
        }


_classifier_instance = None
_classifier_load_failed = False


def get_disease_classifier() -> DiseaseClassifier:
    """
    Resolution order: torch model (the current, validated default) ->
    legacy .joblib model if DISEASE_MODEL_PATH points at one explicitly
    -> stub. Falls back to the stub if a configured model fails to load
    — a version mismatch (torch/sklearn build vs. what trained the file)
    is a real, known risk (it's happened once already in this project's
    own history, with the legacy model), and a broken model file should
    degrade to "no AI available yet" for every request, not take down
    the entire check endpoint on every request forever until someone
    notices and redeploys.
    """
    global _classifier_instance, _classifier_load_failed
    if _classifier_instance is not None:
        return _classifier_instance

    if not _classifier_load_failed:
        # An explicit empty-string setting (decouple's default) should
        # still fall through to the shipped model path, not disable it —
        # only an explicit *different* path should override it.
        torch_path = getattr(settings, "DISEASE_MODEL_TORCH_PATH", "") or TORCH_MODEL_PATH
        if torch_path and os.path.exists(torch_path):
            try:
                _classifier_instance = TorchDiseaseClassifier(torch_path)
                return _classifier_instance
            except Exception:
                import logging
                logging.getLogger(__name__).exception(
                    "Disease detection: failed to load torch model at %s — trying legacy/stub", torch_path
                )
                _classifier_load_failed = True

    legacy_path = getattr(settings, "DISEASE_MODEL_PATH", "")
    if legacy_path and os.path.exists(legacy_path):
        try:
            _classifier_instance = LegacyFeatureDiseaseClassifier(legacy_path)
            return _classifier_instance
        except Exception:
            import logging
            logging.getLogger(__name__).exception(
                "Disease detection: failed to load legacy model at %s — falling back to stub", legacy_path
            )

    _classifier_instance = StubDiseaseClassifier()
    return _classifier_instance


def reset_classifier_cache():
    """Test-only escape hatch — without this, a test that configures
    DISEASE_MODEL_PATH would still get whichever classifier a prior test
    already cached at module level."""
    global _classifier_instance, _classifier_load_failed
    _classifier_instance = None
    _classifier_load_failed = False
