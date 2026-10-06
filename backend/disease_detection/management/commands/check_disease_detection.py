"""
Diagnostic command for the disease detection module — run this after
any deployment or config change to confirm the whole pipeline is
actually wired up correctly, without digging through logs or testing
via the UI blind.

Usage:
    python manage.py check_disease_detection

Checks, in order:
  1. Is torch installed and importable?
  2. Does the shipped model file exist, and does it load correctly?
  3. Is a Google Cloud Vision API key configured, and does it actually
     work (a real, tiny, live API call — not just "is the setting set")?
  4. End-to-end: run an actual prediction against a real animal photo if
     one is provided (--image PATH), or a synthetic image otherwise.

Exits non-zero if anything critical (torch, the model file) is broken,
so it's also safe to use in a deploy pipeline as a smoke test.
"""

import os
import sys
import tempfile

from django.core.management.base import BaseCommand


GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"


def ok(msg):
    return f"{GREEN}✓{RESET} {msg}"


def fail(msg):
    return f"{RED}✗{RESET} {msg}"


def warn(msg):
    return f"{YELLOW}!{RESET} {msg}"


class Command(BaseCommand):
    help = "Diagnose the disease detection pipeline: torch, model loading, Vision API, and a live end-to-end prediction."

    def add_arguments(self, parser):
        parser.add_argument(
            "--image", type=str, default=None,
            help="Path to a real animal photo to run an actual prediction against. "
                 "Without this, a synthetic test image is used instead (fine for "
                 "checking the pipeline runs, useless for checking accuracy).",
        )

    def handle(self, *args, **options):
        had_critical_failure = False

        # --- 1. torch ---
        self.stdout.write("\n1. Checking torch installation...")
        try:
            import torch
            self.stdout.write(ok(f"torch {torch.__version__} importable"))
        except ImportError as e:
            self.stdout.write(fail(f"torch is NOT installed or failed to import: {e}"))
            self.stdout.write(fail("Run: pip install -r requirements.txt"))
            had_critical_failure = True

        # --- 2. Model file + loading ---
        self.stdout.write("\n2. Checking the trained model...")
        from disease_detection import classifier as classifier_module

        model_path = classifier_module.TORCH_MODEL_PATH
        if not os.path.exists(model_path):
            self.stdout.write(fail(f"Model file not found at {model_path}"))
            self.stdout.write(fail("Did the disease_detection/model_data/torch_v1/ folder come through when you copied the project?"))
            had_critical_failure = True
        else:
            size_mb = os.path.getsize(model_path) / 1e6
            self.stdout.write(ok(f"Model file found ({size_mb:.1f}MB)"))

            classifier_module.reset_classifier_cache()
            resolved = classifier_module.get_disease_classifier()
            classname = type(resolved).__name__

            if classname == "TorchDiseaseClassifier":
                self.stdout.write(ok(f"Loaded successfully — {resolved.model_version}"))
            elif classname == "StubDiseaseClassifier":
                self.stdout.write(fail("Fell back to the STUB classifier — the real model failed to load."))
                self.stdout.write(fail("Check the server logs just above this for the actual exception (search for 'Disease detection: failed to load torch model')."))
                had_critical_failure = True
            else:
                self.stdout.write(warn(f"Resolved to {classname} (the legacy .joblib model) — DISEASE_MODEL_TORCH_PATH may be misconfigured."))

        # --- 2b. Cattle-only species gate ---
        self.stdout.write("\n2b. Checking the cattle-only species gate...")
        from disease_detection.species_gate import gate_enabled, get_species_gate, reset_species_gate_cache

        if not gate_enabled():
            self.stdout.write(warn("DISEASE_CATTLE_GATE_ENABLED is False — goats, camels, people etc. will NOT be rejected locally."))
        else:
            reset_species_gate_cache()
            if get_species_gate() is None:
                self.stdout.write(fail("Species gate failed to load — non-cattle photos will NOT be rejected locally (it fails open)."))
                self.stdout.write(fail("Check disease_detection/model_data/species_gate/yolox_s.onnx exists, and the server log for the exception."))
                had_critical_failure = True
            else:
                self.stdout.write(ok("Species gate loaded (ImageNet head + YOLOX-S detector)"))

        # --- 3. Google Vision (OPTIONAL — off by default) ---
        self.stdout.write("\n3. Checking Google Cloud Vision API (optional)...")
        from django.conf import settings
        api_key = getattr(settings, "GOOGLE_CLOUD_VISION_API_KEY", "")
        use_vision = getattr(settings, "DISEASE_QUALITY_USE_VISION", False)

        if not use_vision:
            self.stdout.write(ok("Google Vision is NOT used by the disease quality gate (DISEASE_QUALITY_USE_VISION=False). "
                                  "By design: the local species gate carries the cattle-only check, with no network "
                                  "dependency, so a Vision outage can never block real cows."))
        elif not api_key:
            self.stdout.write(warn("DISEASE_QUALITY_USE_VISION=True but no GOOGLE_CLOUD_VISION_API_KEY is set — "
                                    "the quality gate will use LOCAL-ONLY checks (which include the species gate)."))
        else:
            self.stdout.write(f"Vision enabled, key configured ({api_key[:6]}...{api_key[-4:]}) — testing with a live request...")
            from disease_detection.quality import GoogleVisionQualityProvider

            test_image_path = self._make_synthetic_image()
            try:
                provider = GoogleVisionQualityProvider(api_key)
                result = provider.check(test_image_path)
                if result["provider"] == "google_vision":
                    self.stdout.write(ok("Vision API responded successfully — key is valid and working."))
                elif result["provider"].startswith("vision_error"):
                    self.stdout.write(fail("Vision API call failed — the key may be invalid, unrestricted-but-billing-disabled, "
                                            "or the Cloud Vision API isn't enabled on that Google Cloud project."))
                    self.stdout.write(fail("Vision fails CLOSED: while it is enabled and failing, every photo is rejected. "
                                            "Set DISEASE_QUALITY_USE_VISION=False to rely on the local gate alone."))
                else:
                    self.stdout.write(warn(f"Unexpected provider result: {result['provider']}"))
            finally:
                os.unlink(test_image_path)

        # --- 4. End-to-end prediction ---
        self.stdout.write("\n4. Running an end-to-end prediction...")
        image_path = options.get("image")
        cleanup = False
        if image_path:
            if not os.path.exists(image_path):
                self.stdout.write(fail(f"--image path does not exist: {image_path}"))
                image_path = None
        if not image_path:
            image_path = self._make_synthetic_image()
            cleanup = True
            self.stdout.write(warn("No --image given — using a synthetic test image. This proves the "
                                    "pipeline RUNS end-to-end, but the result below is meaningless for "
                                    "accuracy (it's not a real animal photo). Re-run with "
                                    "--image /path/to/a/real/cow/photo.jpg for a real check."))

        try:
            from disease_detection.quality import get_quality_provider
            classifier_module.reset_classifier_cache()
            quality_result = get_quality_provider().check(image_path)
            self.stdout.write(f"   Quality check: passed={quality_result['passed']}, issues={quality_result['issues']}")

            if quality_result["checked"] and not quality_result["passed"]:
                self.stdout.write(warn("Quality gate rejected the image — classifier was correctly NOT called."))
            else:
                prediction = classifier_module.get_disease_classifier().predict(image_path)
                self.stdout.write(ok(f"Prediction: {prediction['result']} ({prediction['confidence']}% confidence)"))
                self.stdout.write(f"   Full breakdown: {prediction['probabilities']}")
                self.stdout.write(f"   Model version: {prediction['model_version']}")
        except Exception as e:
            self.stdout.write(fail(f"Prediction pipeline raised an exception: {e}"))
            had_critical_failure = True
        finally:
            if cleanup:
                os.unlink(image_path)

        # --- Summary ---
        self.stdout.write("\n" + "=" * 60)
        if had_critical_failure:
            self.stdout.write(fail("One or more CRITICAL checks failed — see above."))
            sys.exit(1)
        else:
            self.stdout.write(ok("All critical checks passed. See any warnings above for optional improvements."))

    def _make_synthetic_image(self):
        from PIL import Image
        import numpy as np

        rng = np.random.RandomState(42)
        arr = np.full((300, 300, 3), (140, 110, 90), dtype=np.uint8)
        arr = np.clip(arr.astype(int) + rng.randint(-30, 30, size=(300, 300, 3)), 0, 255).astype(np.uint8)
        fd, path = tempfile.mkstemp(suffix=".jpg")
        os.close(fd)
        Image.fromarray(arr).save(path)
        return path
