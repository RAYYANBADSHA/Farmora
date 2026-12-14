"""
Cattle-only species gate — runs BEFORE the disease classifier.

WHY THIS EXISTS
The disease model only knows three outcomes (Healthy / LSD / FMD) and was
trained on cattle only. A softmax classifier has no "none of the above":
shown a goat it answered "Healthy 100%", shown a human foot it answered
"FMD 99.9%". The classifier can't fix this on its own, so this module asks
a separate question first — "is this a photo of cattle at all?" — and the
quality gate (quality.py) rejects the photo with the issue code
`not_cattle` when the answer is no.

HOW IT DECIDES (two independent local models, no API key, no network)
1. ImageNet head of the MobileNetV2 backbone already shipped in this repo.
   P(ox) + P(water buffalo) + P(bison) >= IMAGENET_ACCEPT  -> cattle.
   (Fast path: most normal cattle photos stop here.)
2. Otherwise, a YOLOX-S COCO detector (Apache-2.0, see
   model_data/species_gate/NOTICE.md) is asked for a "cow" detection with
   score >= YOLOX_COW_ACCEPT -> cattle.
3. Veto A: if the detector says cow but the ImageNet model is nearly sure
   it is some OTHER hoofed animal (goat/sheep-like, gazelle, camel, ...),
   the two models disagree strongly -> not cattle.
4. Veto B (detector overrules ImageNet): ImageNet's "ox" class is
   scene-biased — a herd of HORSES on grass scored ox=0.48. So unless
   ImageNet is very sure (>= IMAGENET_CONFIDENT), the detector is also
   consulted: if it finds NO cow but is very sure it sees a different
   animal or a person (>= OTHER_ANIMAL_VETO), the photo is rejected.
5. Veto C (only when the detector ALONE says cow, i.e. ImageNet sees no
   cattle): the COCO detector over-calls "cow" on other big animals
   (hippo 0.89, ostrich 0.69, goats 0.67). So that path is rejected when
   (a) the detector sees another animal about as strongly as the cow
   (DETECTOR_CONFLICT_*), or (b) ImageNet confidently names some OTHER
   animal (>= IMAGENET_OTHER_TOP1).

WHAT WE MEASURED (and what we did not)
115 real photos run through this exact code: 24 real cattle (the project's
own photos incl. close-ups and LSD/FMD animals, plus an ImageNet "ox") and
91 non-cattle (87 real: people, goats, a camel, horses, dogs, zebra,
elephants, hippo, ostrich, ibex, ram, gazelle, impala, llama, wild boar,
birds, farm objects, cartoons...; plus 4 synthetic blank/noise images).
Result: 22/24 cattle accepted, 1/91 non-cattle accepted (a wild boar, which
both models read as bison/ox). The 2 rejected cattle were both LSD-affected
animals (an extreme skin-only close-up, and a diseased cow that looks
camel-like to ImageNet). Water buffalo and bison (2/2) are accepted: these
models cannot tell them from cattle.
The rules were tuned on part of these same images and several margins are
thin (cow 0.52 vs ostrich 0.59 on veto C; cow-face "dog" 0.85 vs horses
0.94 on veto B), so the numbers are optimistic and the sample is small.
Run `python manage.py check_species_gate --cattle-dir ... --other-dir ...`
on your own labelled photos to get a real estimate before relying on it.

KNOWN LIMITS
- A pure skin close-up with no recognisable animal in frame is rejected.
  The UI asks for the body or head to be visible for this reason.
- It cannot tell a cow from a buffalo or bison (ImageNet itself often
  calls cows "water buffalo"), so those photos are accepted, as was a wild
  boar. The disease model was not validated on buffalo. Listings are
  protected separately: only listings whose animal_type is COW are ever
  screened. The only way to close this gap properly is to TRAIN a dedicated
  cattle-vs-not-cattle head on real cattle photos vs. real non-cattle
  photos (incl. buffalo/boar) — generic ImageNet/COCO models can't.
- Independence: this gate needs no network and no API key. Google Vision is
  optional (DISEASE_QUALITY_USE_VISION, default False) and not relied on.
- Fails OPEN: if the models can't be loaded the gate reports "unavailable"
  and the photo continues to the classifier (same philosophy as the rest
  of this module — an infrastructure problem should not block every
  user). `check_disease_detection` reports this state.

Models are loaded lazily and cached; both are guarded by a lock because
neither OpenCV's DNN nets nor torch modules are documented thread-safe.
"""

import logging
import os
import threading

from django.conf import settings

logger = logging.getLogger(__name__)

_BASE_DIR = os.path.dirname(__file__)
YOLOX_PATH = os.path.join(_BASE_DIR, "model_data", "species_gate", "yolox_s.onnx")
IMAGENET_BACKBONE_PATH = os.path.join(_BASE_DIR, "model_data", "torch_v1", "imagenet_backbone_mobilenetv2_w1.pth")

# ImageNet-1k class indices (0-based).
IMAGENET_CATTLE = (345, 346, 347)  # ox, water buffalo, bison
IMAGENET_OTHER_UNGULATES = (348, 349, 350, 351, 352, 353, 354, 355)  # ram, bighorn, ibex, hartebeest, impala, gazelle, Arabian camel, llama
COCO_COW = 19

# COCO classes that are definitely not cattle: person, bird, cat, dog, horse,
# sheep, elephant, bear, zebra, giraffe.
COCO_NON_CATTLE = (0, 14, 15, 16, 17, 18, 20, 21, 22, 23)

# 0.10, not 0.15: sick cows score low here. An LSD cow covered in spots got
# 0.12 (ImageNet's top guess was another animal) and a lesion close-up 0.11,
# while every non-cattle photo tested (goats, camels, people, cats, objects,
# noise) stayed at or below 0.06. Horses reach 0.40 but are caught by the
# detector veto below.
IMAGENET_ACCEPT = 0.10
IMAGENET_CONFIDENT = 0.80  # at/above this, accept without consulting the detector
# Veto C (detector-only path). Margins are THIN and were set on a small sample:
# a real Holstein that ImageNet calls "Walker hound" scores 0.52, an ostrich
# that the detector calls "cow" is called "ostrich" at 0.59.
DETECTOR_CONFLICT_OTHER = 0.80  # detector sees another animal at least this strongly...
DETECTOR_CONFLICT_MARGIN = 0.15  # ...and the cow score doesn't beat it by this much -> conflict
IMAGENET_OTHER_TOP1 = 0.55  # ImageNet top-1 is a non-cattle class at/above this -> reject
OTHER_ANIMAL_VETO = 0.90  # detector must be THIS sure it's another animal (margin is thin: see tests)
YOLOX_COW_ACCEPT = 0.40
VETO_CATTLE_BELOW = 0.05
VETO_OTHER_UNGULATE_ABOVE = 0.40
YOLOX_INPUT_SIZE = 640
NMS_SCORE_FLOOR = 0.05
NMS_IOU = 0.45
IMAGENET_INPUT_SIZE = 224


def _load_rgb(image_path):
    """PIL, with EXIF orientation applied, so a phone photo stored sideways
    is judged the way the person actually sees it."""
    from PIL import Image, ImageOps

    with Image.open(image_path) as im:
        return ImageOps.exif_transpose(im).convert("RGB")


class SpeciesGate:
    def __init__(self):
        import cv2
        import torch

        from .vendor.pytorchcv_min.mobilenetv2 import mobilenetv2_w1

        if not os.path.exists(YOLOX_PATH):
            raise FileNotFoundError(f"Species gate detector not found at {YOLOX_PATH}")
        if not os.path.exists(IMAGENET_BACKBONE_PATH):
            raise FileNotFoundError(f"ImageNet backbone not found at {IMAGENET_BACKBONE_PATH}")

        self._torch = torch
        self._cv2 = cv2

        state = torch.load(IMAGENET_BACKBONE_PATH, map_location="cpu", weights_only=True)
        model = mobilenetv2_w1(pretrained=False)
        model.load_state_dict(state, strict=True)  # full 1000-class head
        model.eval()
        self._imagenet = model
        self._mean = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)
        self._std = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)

        self._yolox = cv2.dnn.readNetFromONNX(YOLOX_PATH)
        self._grids, self._strides = self._build_grids(YOLOX_INPUT_SIZE)

        self._torch_lock = threading.Lock()
        self._yolox_lock = threading.Lock()

    @staticmethod
    def _build_grids(size):
        import numpy as np

        grids, strides = [], []
        for stride in (8, 16, 32):
            n = size // stride
            xv, yv = np.meshgrid(np.arange(n), np.arange(n))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), stride))
        return np.concatenate(grids), np.concatenate(strides)

    def _imagenet_scores(self, rgb):
        import numpy as np
        from PIL import Image

        im = rgb.resize((IMAGENET_INPUT_SIZE, IMAGENET_INPUT_SIZE), Image.BILINEAR)
        arr = np.asarray(im, dtype=np.float32) / 255.0
        x = self._torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
        x = (x - self._mean) / self._std
        with self._torch_lock, self._torch.no_grad():
            probs = self._torch.softmax(self._imagenet(x).flatten(1), dim=1)[0]
        top_index = int(probs.argmax())
        top_prob = float(probs[top_index])
        # Probability that ImageNet's #1 guess is a NON-cattle class (0 when its #1 guess is a cattle class).
        top_other = 0.0 if top_index in IMAGENET_CATTLE else top_prob
        return (
            float(probs[list(IMAGENET_CATTLE)].sum()),
            float(probs[list(IMAGENET_OTHER_UNGULATES)].sum()),
            top_other,
        )

    def _yolox_scores(self, rgb):
        """(best 'cow' score, best 'definitely-not-cattle animal/person'
        score) among the boxes that survive non-maximum suppression."""
        import numpy as np

        cv2 = self._cv2
        bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
        h, w = bgr.shape[:2]
        size = YOLOX_INPUT_SIZE
        ratio = min(size / h, size / w)
        nh, nw = max(1, int(h * ratio)), max(1, int(w * ratio))
        canvas = np.full((size, size, 3), 114, np.uint8)
        canvas[:nh, :nw] = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
        blob = canvas.transpose(2, 0, 1)[None].astype(np.float32)

        with self._yolox_lock:
            self._yolox.setInput(blob)
            out = self._yolox.forward()[0]

        # Decode YOLOX's raw grid output into boxes (centre x/y, w/h).
        out[:, :2] = (out[:, :2] + self._grids) * self._strides
        out[:, 2:4] = np.exp(out[:, 2:4]) * self._strides

        scores = out[:, 4:5] * out[:, 5:]  # objectness * class prob
        best_class = scores.argmax(1)
        best_score = scores[np.arange(len(scores)), best_class]
        keep = best_score > NMS_SCORE_FLOOR
        if not keep.any():
            return 0.0, 0.0
        boxes, best_class, best_score = out[keep, :4], best_class[keep], best_score[keep]

        # Class-AGNOSTIC non-maximum suppression: on any one object the
        # detector's strongest label wins. This matters: a goat that the
        # detector calls "dog 0.70" also produces a weaker "cow 0.43" box
        # on the same animal, and that runner-up must not count as cattle.
        xywh = np.stack([boxes[:, 0] - boxes[:, 2] / 2, boxes[:, 1] - boxes[:, 3] / 2, boxes[:, 2], boxes[:, 3]], 1)
        kept = cv2.dnn.NMSBoxes(xywh.tolist(), best_score.tolist(), NMS_SCORE_FLOOR, NMS_IOU)
        kept = np.array(kept).reshape(-1)
        if kept.size == 0:
            return 0.0, 0.0
        kept_scores, kept_classes = best_score[kept], best_class[kept]
        cow_scores = kept_scores[kept_classes == COCO_COW]
        other_scores = kept_scores[np.isin(kept_classes, COCO_NON_CATTLE)]
        return (
            float(cow_scores.max()) if cow_scores.size else 0.0,
            float(other_scores.max()) if other_scores.size else 0.0,
        )

    def check(self, image_path: str) -> dict:
        rgb = _load_rgb(image_path)
        imagenet_cattle, imagenet_other, top_other = self._imagenet_scores(rgb)

        def result(is_cattle, reason, cow=None, other=None):
            return self._result(is_cattle, reason, imagenet_cattle, imagenet_other, cow, other, top_other)

        # Fast path: ImageNet is very sure -> no need to run the detector.
        if imagenet_cattle >= IMAGENET_CONFIDENT:
            return result(True, "imagenet_cattle")

        cow, other_animal = self._yolox_scores(rgb)

        if imagenet_cattle >= IMAGENET_ACCEPT:
            # ImageNet leans cattle but isn't sure — the detector gets a veto.
            if cow < YOLOX_COW_ACCEPT and other_animal >= OTHER_ANIMAL_VETO:
                return result(False, "detector_other_animal", cow, other_animal)
            return result(True, "imagenet_cattle", cow, other_animal)

        # From here ImageNet sees (almost) no cattle: the detector alone has to carry it.
        if cow < YOLOX_COW_ACCEPT:
            return result(False, "no_cattle_found", cow, other_animal)
        if imagenet_cattle < VETO_CATTLE_BELOW and imagenet_other >= VETO_OTHER_UNGULATE_ABOVE:
            return result(False, "other_animal_veto", cow, other_animal)
        if other_animal >= DETECTOR_CONFLICT_OTHER and (cow - other_animal) < DETECTOR_CONFLICT_MARGIN:
            return result(False, "detector_conflict", cow, other_animal)
        if top_other >= IMAGENET_OTHER_TOP1:
            return result(False, "imagenet_other_animal", cow, other_animal)
        return result(True, "detector_cow", cow, other_animal)

    @staticmethod
    def _result(is_cattle, reason, imagenet_cattle, imagenet_other, yolox_cow, yolox_other, imagenet_top_other=0.0):
        return {
            "is_cattle": is_cattle,
            "reason": reason,
            "imagenet_cattle": round(imagenet_cattle, 3),
            "imagenet_other_ungulate": round(imagenet_other, 3),
            "imagenet_top_other": round(imagenet_top_other, 3),
            "yolox_cow": None if yolox_cow is None else round(yolox_cow, 3),
            "yolox_other_animal": None if yolox_other is None else round(yolox_other, 3),
        }


_gate_instance = None
_gate_load_failed = False
_gate_lock = threading.Lock()


def get_species_gate():
    """Cached gate, or None if it can't be loaded (callers fail open)."""
    global _gate_instance, _gate_load_failed
    if _gate_instance is not None:
        return _gate_instance
    if _gate_load_failed:
        return None
    with _gate_lock:
        if _gate_instance is None and not _gate_load_failed:
            try:
                _gate_instance = SpeciesGate()
            except Exception:
                logger.exception("Species gate: failed to load — cattle-only check is DISABLED until fixed")
                _gate_load_failed = True
    return _gate_instance


def reset_species_gate_cache():
    """Test-only escape hatch."""
    global _gate_instance, _gate_load_failed
    _gate_instance = None
    _gate_load_failed = False


def gate_enabled() -> bool:
    return bool(getattr(settings, "DISEASE_CATTLE_GATE_ENABLED", True))


def species_issues(image_path: str):
    """
    What quality.py calls. Returns (blocking_issues, info_issues).
    blocking_issues contains "not_cattle" when the photo should be rejected.
    info_issues contains "species_check_unavailable" when the gate could
    not run (fail-open: the photo continues to the classifier).
    """
    if not gate_enabled():
        return [], []
    gate = get_species_gate()
    if gate is None:
        return [], ["species_check_unavailable"]
    try:
        result = gate.check(image_path)
    except Exception:
        logger.exception("Species gate: check raised for %s — failing open", image_path)
        return [], ["species_check_unavailable"]
    logger.info("Species gate: %s", result)
    return ([] if result["is_cattle"] else ["not_cattle"]), []
