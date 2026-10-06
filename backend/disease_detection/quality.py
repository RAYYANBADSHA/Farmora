"""
Image quality gate — stage 1 of the pipeline per scope doc 6.8: verify
image quality, detect blur, confirm animal presence, before spending a
classification on a photo that can't support one.

Same pluggable pattern as classifier.py / vet/video.py, with one change
from the original design: LOCAL checks (blur, resolution, brightness) now
always run, regardless of whether Vision API is configured. The original
version's docstring claimed Vision's IMAGE_PROPERTIES gave "a rough
blur/quality proxy" — it doesn't; IMAGE_PROPERTIES returns dominant
colors, not a sharpness score, and the actual request payload never even
asked for that feature. There was no blur detection in this file at all.
Blur is exactly the failure mode most likely for this product's real
users (a phone photo of an animal in a field, often one-handed, often in
a hurry) — the standard local technique (variance of the Laplacian; see
BlurDetector below) needs no network call and no API key, so it isn't
gated behind Vision being configured at all.

Without a GOOGLE_CLOUD_VISION_API_KEY configured, animal-presence
detection falls back to a local heuristic (LocalAnimalPresenceHeuristic)
instead of being skipped outright — see that class's docstring for what
it can and can't actually tell you. `checked` reports whether *any* check
ran; `provider` says which one. A listing/report showing "quality check:
not available" would be honest only if genuinely nothing ran — that's no
longer the normal case, local blur detection always runs.
"""

import base64
import requests
from django.conf import settings

from .species_gate import species_issues


class ImageQualityProvider:
    def check(self, image_path: str) -> dict:
        raise NotImplementedError


class BlurDetector:
    """Variance of the Laplacian — a standard, well-established local
    sharpness measure (no network call, no model, just edge-response
    variance: a sharp image has lots of high-frequency edge content, a
    blurry one doesn't). Threshold chosen conservatively (rejects only
    clearly, unusably blurry photos) since a false rejection costs a
    seller a re-upload, but a false pass just means the classifier sees
    a slightly soft image, which it's reasonably robust to."""

    BLUR_THRESHOLD = 40.0
    MIN_DIMENSION = 200  # below this, even the classifier's 160x160 resize is upsampling noise

    def check(self, image_path: str) -> dict:
        import cv2

        image = cv2.imread(image_path)
        if image is None:
            return {"passed": False, "issues": ["unreadable_image"]}

        issues = []
        h, w = image.shape[:2]
        if min(h, w) < self.MIN_DIMENSION:
            issues.append("resolution_too_low")

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        laplacian_var = cv2.Laplacian(gray, cv2.CV_64F).var()
        if laplacian_var < self.BLUR_THRESHOLD:
            issues.append("image_too_blurry")

        # Near-uniform brightness (all black, all white, a dark barn
        # interior with no visible animal detail) — mean far from mid-
        # range AND very low variance together, not either alone, since
        # a genuinely dark- or light-coated animal can legitimately have
        # a skewed mean.
        mean_brightness = gray.mean()
        if gray.std() < 15 and (mean_brightness < 30 or mean_brightness > 225):
            issues.append("poor_lighting")

        return {"passed": len(issues) == 0, "issues": issues, "laplacian_variance": round(float(laplacian_var), 1)}


class LocalAnimalPresenceHeuristic:
    """
    A deliberately weak, honest substitute for real animal detection when
    Vision API isn't configured or is unavailable. This can NOT tell you
    "this is a cow" — it can only rule out a few things that are clearly
    NOT an animal photo: a near-solid-color image (a screenshot of a
    form, a photo taken with the lens covered, a blank wall) and an
    extreme aspect ratio (a screenshotted document or banner rather than
    a photo). It will pass photos of dogs, empty fields, and people
    along with cattle — it is a floor, not a real presence check. Never
    report this provider as "animal_confirmed"; it only reports the
    absence of the most obvious non-animal cases.
    """

    def check(self, image_path: str) -> dict:
        import cv2
        import numpy as np

        image = cv2.imread(image_path)
        if image is None:
            return {"passed": False, "issues": ["unreadable_image"]}

        issues = []
        h, w = image.shape[:2]
        aspect = max(h, w) / max(1, min(h, w))
        if aspect > 3.5:
            issues.append("unusual_aspect_ratio")

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        # A real photo of an animal in any real-world setting has visible
        # texture/edges somewhere in frame; a near-blank image doesn't.
        if gray.std() < 8:
            issues.append("no_visible_subject")

        return {"passed": len(issues) == 0, "issues": issues}


class StubImageQualityProvider(ImageQualityProvider):
    """No longer used as the sole check (see module docstring — local
    blur detection always runs now), kept for tests and as the base for
    LocalOnlyQualityProvider below."""

    def check(self, image_path: str) -> dict:
        return {"checked": False, "passed": True, "issues": [], "provider": "stub"}


class LocalOnlyQualityProvider(ImageQualityProvider):
    """Used when GOOGLE_CLOUD_VISION_API_KEY isn't configured, or when
    Vision fails at request time — runs BlurDetector +
    LocalAnimalPresenceHeuristic, both purely local, no network call."""

    def __init__(self):
        self.blur = BlurDetector()
        self.presence = LocalAnimalPresenceHeuristic()

    def check(self, image_path: str) -> dict:
        blur_result = self.blur.check(image_path)
        presence_result = self.presence.check(image_path)
        # Local cattle-only guard (species_gate.py): without a Vision key
        # this is the ONLY thing that can tell a cow from a goat or a person.
        species_blocking, species_info = species_issues(image_path)
        issues = blur_result["issues"] + presence_result["issues"] + species_blocking + species_info
        return {
            "checked": True,
            "passed": blur_result["passed"] and presence_result["passed"] and not species_blocking,
            "issues": issues,
            "provider": "local_only",
        }


class GoogleVisionQualityProvider(ImageQualityProvider):
    """
    Vision's LABEL_DETECTION for animal-presence confirmation (a real
    signal Vision actually provides, unlike the blur claim this docstring
    used to make), combined with the same local BlurDetector everyone
    else gets — Vision has no blur/sharpness feature to call for that.

    INCIDENT (real, from production testing): a photo of a human foot was
    classified as FMD-positive at 99.93% confidence, because it passed
    this quality gate. Root cause: ANIMAL_LABELS used to include the bare
    words "animal" and "mammal" — generic taxonomic labels that Vision's
    general-purpose label detection sometimes applies to ambiguous
    close-up human body-part photos (a documented quirk of
    general-purpose image labeling, not specific to this API). A human
    foot close-up plausibly got tagged with a generic label like "Mammal"
    and sailed straight through.

    Fix has two layers, not one, because the failure mode is "a human
    photo slipped past an animal check" rather than "the animal check was
    too strict" — loosening is the wrong direction to fix this in:
      1. HUMAN_EXCLUSION_LABELS: an explicit, hard rejection list. If
         Vision returns ANY human-indicating label, the check fails
         regardless of what else it also returned — a photo can't be
         both correctly animal-detected AND show a person/hand/foot, so
         there's no legitimate case this excludes.
      2. ANIMAL_LABELS no longer accepts the bare generic terms "animal"
         / "mammal" on their own — every accepted label now names an
         actual livestock species or category, which Vision is not
         reasonably going to apply to a human photo.
    Belt-and-suspenders on purpose: layer 1 catches this specific
    incident even if layer 2's list is incomplete; layer 2 reduces how
    often layer 1's list needs to be exhaustive.
    """

    ENDPOINT = "https://vision.googleapis.com/v1/images:annotate"
    # Cattle-specific only — this is the trained model's actual coverage
    # (see model_data/torch_v1/training_report.json's dataset provenance).
    # "livestock"/"animal"/"mammal" deliberately excluded, see class
    # docstring incident write-up — those generic terms are exactly what
    # let a human photo through before.
    ANIMAL_LABELS = {"cattle", "cow", "calf", "bull", "ox", "bovine",
                      "dairy cow", "beef cattle"}
    # SECOND INCIDENT (real, from production testing): a photo of a goat
    # was screened and returned "Healthy" at 99.99% confidence. The model
    # was trained on cattle only — it was never wrong about a goat's
    # health, it was answering a question it has no basis to answer at
    # all, and nothing stopped it from trying. Vision reliably labels
    # goats/sheep/etc. by name, so use that same signal to catch this
    # before the classifier ever runs — same principle as
    # HUMAN_EXCLUSION_LABELS below, applied to the species-scope problem
    # instead of the not-an-animal-at-all problem.
    NON_CATTLE_LIVESTOCK_LABELS = {
        "goat", "sheep", "lamb", "buffalo", "water buffalo", "camel",
        "horse", "pig", "chicken", "poultry", "donkey", "mule",
    }
    # Any of these present, regardless of any ANIMAL_LABELS match, fails the
    # check. Deliberately broad — a false rejection just costs a seller a
    # re-upload; a false pass is what caused the actual incident above.
    HUMAN_EXCLUSION_LABELS = {
        "person", "human", "man", "woman", "child", "human body", "human leg",
        "human foot", "hand", "finger", "toe", "nail", "arm", "human hair",
        "face", "human face", "selfie", "skin", "barefoot", "leg", "foot",
    }

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.blur = BlurDetector()
        self.local_presence = LocalAnimalPresenceHeuristic()

    def check(self, image_path: str) -> dict:
        blur_result = self.blur.check(image_path)
        # Independent, local second opinion on "is this cattle?" — runs even
        # though Vision is configured, so a Vision miss (wrong/missing label,
        # quota error, label vocabulary drift) can no longer be the ONLY
        # thing standing between a non-cow photo and the classifier.
        species_blocking, species_info = species_issues(image_path)

        with open(image_path, "rb") as f:
            content = base64.b64encode(f.read()).decode("utf-8")

        payload = {
            "requests": [{
                "image": {"content": content},
                "features": [
                    {"type": "LABEL_DETECTION", "maxResults": 15},
                    {"type": "SAFE_SEARCH_DETECTION"},
                ],
            }]
        }

        try:
            response = requests.post(
                self.ENDPOINT, params={"key": self.api_key}, json=payload, timeout=10
            )
            response.raise_for_status()
            data = response.json()["responses"][0]
        except (requests.RequestException, KeyError, IndexError):
            # THIRD INCIDENT (real, from production testing): a Vision API
            # key was configured, but a human foot photo still got a
            # confident FMD result. Root cause found on review: this
            # except block used to run the classifier if the (very weak)
            # LocalAnimalPresenceHeuristic passed — and it will pass
            # almost any normal, non-blank, non-blurry photo, human or
            # not, since it can only rule out blank images and extreme
            # aspect ratios. A Vision failure was silently downgrading
            # real species/human detection to "not blank" and nobody
            # could tell from the response that Vision hadn't actually
            # run — quality_issues only surfaces in the UI when the
            # overall check fails, and the weak local check being
            # satisfied made it "pass" anyway.
            #
            # Fixed direction: when Vision is CONFIGURED (this class only
            # gets built when an API key exists) but fails at request
            # time, that is exactly the situation where we can least
            # afford to guess — fail closed. The photo gets INCONCLUSIVE
            # with a clear "try again" message, not a classifier result
            # running on materially weaker checks than the ones actually
            # configured. This local heuristic is only ever a reasonable
            # default when Vision was never configured at all (see
            # LocalOnlyQualityProvider) — it is not an acceptable
            # substitute for a Vision call that was expected to happen
            # and didn't.
            presence_result = self.local_presence.check(image_path)
            issues = (list(blur_result["issues"]) + list(presence_result["issues"])
                      + species_blocking + species_info + ["quality_check_unavailable_try_again"])
            return {
                "checked": True,
                "passed": False,
                "issues": issues,
                "provider": "vision_error_fail_closed",
            }

        issues = list(blur_result["issues"]) + species_blocking + species_info
        labels = {l["description"].lower() for l in data.get("labelAnnotations", [])}

        # Order matters: human-exclusion first (most severe — never worth
        # showing a health result at all), then species-scope (a real
        # animal, just not one the model was trained on), then the
        # general presence check last (nothing matched either way).
        # Deliberately fail on a non-cattle match even if a cattle label
        # ALSO appears — a mixed/ambiguous photo shouldn't get a
        # confident cattle-model verdict either.
        if labels & self.HUMAN_EXCLUSION_LABELS:
            issues.append("human_subject_detected")
        elif labels & self.NON_CATTLE_LIVESTOCK_LABELS:
            issues.append("non_cattle_species_detected")
        elif not (labels & self.ANIMAL_LABELS):
            issues.append("no_animal_detected")

        adult_or_violence = data.get("safeSearchAnnotation", {})
        if adult_or_violence.get("violence") in ("LIKELY", "VERY_LIKELY"):
            issues.append("inappropriate_content")

        # "species_check_unavailable" is informational (the local gate failed
        # open) — it must not by itself fail an otherwise-clean photo.
        blocking = [i for i in issues if i != "species_check_unavailable"]
        return {"checked": True, "passed": len(blocking) == 0, "issues": issues, "provider": "google_vision"}


def get_quality_provider() -> ImageQualityProvider:
    """
    The local species gate (species_gate.py) is the cattle-only guarantee and
    needs no network or key. Google Vision is an OPTIONAL extra, used only if
    DISEASE_QUALITY_USE_VISION=True AND a key is set — so having a key in .env
    no longer makes Vision a dependency of this module: a Vision outage, quota
    error or odd label can't block real cows, and photos aren't sent to Google
    unless you opt in.
    """
    api_key = getattr(settings, "GOOGLE_CLOUD_VISION_API_KEY", "")
    if api_key and getattr(settings, "DISEASE_QUALITY_USE_VISION", False):
        return GoogleVisionQualityProvider(api_key)
    return LocalOnlyQualityProvider()
