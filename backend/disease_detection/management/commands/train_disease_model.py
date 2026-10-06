"""
Train the disease classifier on real labeled images.

Usage:
    python manage.py train_disease_model \
        --healthy-dir /path/to/healthy/images \
        --lsd-dir /path/to/lsd/images \
        --fmd-dir /path/to/fmd/images

Each --*-dir is searched recursively for image files (jpg/jpeg/png), so it
doesn't matter if the source zip's internal folder structure has extra
nesting — point each flag at whatever top-level folder contains that
class's images and this will find them.

What this does beyond a plain fit():
- Blur filtering: drops images too blurry to show real texture detail
  (Laplacian-variance check) before they can dilute training signal.
- Augmentation applied AFTER splitting, never before: every real photo
  is assigned to exactly one fold/split first, and only THEN do its
  flipped/rotated/brightness-jittered variants get generated — and only
  within that same fold. Augmenting before splitting would let a
  flipped copy of a training image land in the test set, which the
  model can trivially "predict" since it's near-identical to something
  it trained on — that's data leakage, and it's exactly the kind of bug
  that produces a suspiciously perfect accuracy number that doesn't
  actually generalize. (An earlier version of this script had exactly
  that bug — worth knowing since it's a common one, not a hypothetical.)
- Test/validation folds always evaluate on REAL images only, never
  augmented ones — augmentation is a training-time trick, and a report
  card padded with the model's own generated variants isn't honest.
- 5-fold cross-validation: report a stable, honest accuracy estimate
  rather than one number from a single lucky/unlucky split.
"""

import glob
import os

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from disease_detection.classifier import extract_features_from_array

IMAGE_EXTENSIONS = ("*.jpg", "*.jpeg", "*.png", "*.JPG", "*.JPEG", "*.PNG")


def find_images(directory):
    files = []
    for ext in IMAGE_EXTENSIONS:
        files.extend(glob.glob(os.path.join(directory, "**", ext), recursive=True))
    return sorted(set(files))


def is_too_blurry(image, threshold=30.0):
    import cv2
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var() < threshold


def augmented_variants(image):
    """Yields the original plus a handful of label-preserving
    transformations — none of these change what disease is or isn't
    visible in the photo, just its framing/lighting, which is exactly
    the kind of variation a real uploaded photo will have anyway."""
    import cv2
    import numpy as np

    yield image
    yield cv2.flip(image, 1)  # horizontal flip

    for angle in (-12, 12):
        h, w = image.shape[:2]
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        yield cv2.warpAffine(image, matrix, (w, h), borderMode=cv2.BORDER_REFLECT)

    for factor in (0.75, 1.25):  # brightness jitter
        yield np.clip(image.astype(np.float32) * factor, 0, 255).astype(np.uint8)


class Command(BaseCommand):
    help = "Train the disease classifier on labeled Healthy/LSD/FMD images."

    def add_arguments(self, parser):
        parser.add_argument("--healthy-dir", required=True, help="Folder of healthy animal images")
        parser.add_argument("--lsd-dir", required=True, help="Folder of LSD-infected animal images")
        parser.add_argument("--fmd-dir", required=True, help="Folder of FMD-infected animal images")
        parser.add_argument(
            "--max-per-class", type=int, default=0,
            help="Cap real (pre-augmentation) images per class (0 = use all found) — useful for a quick smoke-test run first.",
        )
        parser.add_argument(
            "--no-augment", action="store_true",
            help="Skip augmentation — train on real images only.",
        )

    def load_real_images(self, class_dirs, cap):
        """Loads and blur-filters real images only — no augmentation, no
        feature extraction yet. Returns {label: [image_array, ...]}."""
        import cv2

        by_class = {}
        for label, directory in class_dirs.items():
            if not os.path.isdir(directory):
                raise CommandError(f"Not a directory: {directory}")
            paths = find_images(directory)
            if not paths:
                raise CommandError(f"No images found under {directory}")
            if cap:
                paths = paths[:cap]

            images = []
            skipped_unreadable = skipped_blurry = 0
            for path in paths:
                image = cv2.imread(path)
                if image is None:
                    skipped_unreadable += 1
                    continue
                if is_too_blurry(image):
                    skipped_blurry += 1
                    continue
                images.append(image)

            self.stdout.write(
                f"{label}: {len(images)} usable "
                f"(skipped {skipped_unreadable} unreadable, {skipped_blurry} too blurry)"
            )
            by_class[label] = images
        return by_class

    def handle(self, *args, **options):
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.model_selection import StratifiedKFold
        from sklearn.metrics import classification_report, accuracy_score
        import joblib

        class_dirs = {
            "HEALTHY": options["healthy_dir"],
            "LSD": options["lsd_dir"],
            "FMD": options["fmd_dir"],
        }
        cap = options["max_per_class"]
        augment = not options["no_augment"]

        by_class = self.load_real_images(class_dirs, cap)
        min_class_count = min(len(v) for v in by_class.values())
        if min_class_count < 20:
            self.stdout.write(self.style.WARNING(
                f"\nSmallest class has only {min_class_count} real source images. "
                "Augmentation helps but can't fully substitute for more real data — "
                "treat that class's reported metrics with proportionally more caution."
            ))

        # Flatten to (image, label) pairs, real images only — this is
        # what gets split into folds. Augmentation happens per-fold,
        # after splitting, never before.
        real_images, real_labels = [], []
        for label, images in by_class.items():
            real_images.extend(images)
            real_labels.extend([label] * len(images))
        real_labels = np.array(real_labels)

        def make_features(images, apply_augmentation):
            X, y_out = [], []
            for image, label in images:
                variants = list(augmented_variants(image)) if apply_augmentation else [image]
                for variant in variants:
                    X.append(extract_features_from_array(variant))
                    y_out.append(label)
            return np.array(X), np.array(y_out)

        self.stdout.write(f"\nTotal real images: {len(real_images)} across {len(by_class)} classes")
        self.stdout.write("Running 5-fold cross-validation (augmentation applied to each fold's "
                           "training portion only — test folds are always real, unaugmented images)...")

        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        fold_accuracies = []
        indices = np.arange(len(real_images))

        for fold_i, (train_idx, test_idx) in enumerate(skf.split(indices, real_labels), start=1):
            train_pairs = [(real_images[i], real_labels[i]) for i in train_idx]
            test_pairs = [(real_images[i], real_labels[i]) for i in test_idx]

            X_train, y_train = make_features(train_pairs, apply_augmentation=augment)
            X_test, y_test = make_features(test_pairs, apply_augmentation=False)

            fold_model = RandomForestClassifier(
                n_estimators=500, max_depth=20, min_samples_leaf=1, class_weight="balanced",
                random_state=42, n_jobs=-1,
            )
            fold_model.fit(X_train, y_train)
            fold_acc = accuracy_score(y_test, fold_model.predict(X_test))
            fold_accuracies.append(fold_acc)
            self.stdout.write(f"  fold {fold_i}: {fold_acc:.1%} (train={len(y_train)} incl. augmented, test={len(y_test)} real)")

        mean_acc = np.mean(fold_accuracies)
        std_acc = np.std(fold_accuracies)
        self.stdout.write(self.style.SUCCESS(
            f"\n5-fold cross-validation accuracy: {mean_acc:.1%} (+/- {std_acc:.1%})"
        ))

        # Per-class report: same discipline — split real images first,
        # augment only the training portion, evaluate on real images only.
        from sklearn.model_selection import train_test_split
        train_idx, val_idx = train_test_split(
            indices, test_size=0.2, stratify=real_labels, random_state=42
        )
        train_pairs = [(real_images[i], real_labels[i]) for i in train_idx]
        val_pairs = [(real_images[i], real_labels[i]) for i in val_idx]
        X_train, y_train = make_features(train_pairs, apply_augmentation=augment)
        X_val, y_val = make_features(val_pairs, apply_augmentation=False)

        report_model = RandomForestClassifier(
            n_estimators=500, max_depth=20, min_samples_leaf=1, class_weight="balanced",
            random_state=42, n_jobs=-1,
        )
        report_model.fit(X_train, y_train)
        self.stdout.write(f"\nPer-class report (held-out real images, {len(y_val)} of them):")
        self.stdout.write(classification_report(y_val, report_model.predict(X_val)))

        # Final shipped model: trained on everything (augmented), since
        # both honest estimates above are already captured and there's
        # no reason to withhold real data from the model that ships.
        X_all, y_all = make_features(list(zip(real_images, real_labels)), apply_augmentation=augment)
        final_model = RandomForestClassifier(
            n_estimators=500, max_depth=20, min_samples_leaf=1, class_weight="balanced",
            random_state=42, n_jobs=-1,
        )
        final_model.fit(X_all, y_all)

        self.stdout.write(self.style.WARNING(
            "\nReport the 5-fold cross-validation number above in your FYP write-up, "
            "not a single train/val split — it's the more statistically honest estimate "
            "at this dataset size. Include real (pre-augmentation) sample counts per class "
            "alongside it, since that context matters for interpreting the number."
        ))

        model_dir = os.path.join(settings.BASE_DIR, "disease_detection", "model_data")
        os.makedirs(model_dir, exist_ok=True)
        import datetime
        version = f"rf-engineered-features-{datetime.date.today().isoformat()}"
        output_path = os.path.join(model_dir, f"disease_classifier_{datetime.date.today().isoformat()}.joblib")

        joblib.dump({
            "classes": sorted(final_model.classes_.tolist()),
            "model": final_model,
            "model_version": version,
        }, output_path)

        self.stdout.write(self.style.SUCCESS(f"\nSaved model to: {output_path}"))
        self.stdout.write(
            f"\nNext step — set this in your .env file:\n"
            f"DISEASE_MODEL_PATH={output_path}\n"
            f"\nThen restart the backend container. get_disease_classifier() will pick it up automatically."
        )
