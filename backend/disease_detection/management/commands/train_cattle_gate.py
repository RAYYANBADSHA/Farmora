"""
Train the permanent "is this a cow?" gate.

    python manage.py train_cattle_gate \
        --cattle-dir /data/cattle            # healthy/, lsd/, fmd/ ... (searched recursively)
        --not-cattle-dir /data/not_cattle    # goat/, sheep/, camel/, horse/, dog/, person/, objects/ ...

Writes disease_detection/model_data/torch_v1/cattle_gate_v1.npz plus
cattle_gate_report.json. Once that file exists the runtime gate
(species_gate.py) uses it automatically — no code change needed.

What makes the result trustworthy:
- Splits are by IMAGE (70/15/15, seeded), done BEFORE any augmentation view
  is generated, so a mirrored copy never straddles train and test.
- Features come from the SAME preprocessing / views the runtime uses, so
  there is no train/serve skew.
- The threshold is chosen on the VALIDATION split only (>= 99.5% of real
  cattle pass), then the untouched TEST split reports cattle recall and how
  many non-cattle photos still get through. Read those two numbers before
  deploying.
- Non-cattle folders are reported per-folder, so you can see e.g. that
  'goat' is still leaking at 8% and add more goat photos.

Non-cattle data you MUST include (the gate only learns what it is shown):
goats, sheep, BUFFALO (rejected by design — a buffalo/ folder is required),
camels, horses/donkeys, dogs/cats, people (faces, full body, feet/hands/skin
close-ups), and everyday objects / furniture / empty scenes. Aim for
>= 300 photos per major group; hard negatives (goats, sheep, buffalo) matter most.
"""
import glob
import json
import os
import random

import numpy as np
from django.core.management.base import BaseCommand, CommandError

from disease_detection import cattle_gate_core as core

EXTS = ("jpg", "jpeg", "jfif", "png", "webp", "bmp")


def find_images(root):
    out = []
    for e in EXTS:
        out += glob.glob(os.path.join(root, "**", f"*.{e}"), recursive=True)
        out += glob.glob(os.path.join(root, "**", f"*.{e.upper()}"), recursive=True)
    return sorted(set(out))


def split(files, rng, frac=(0.70, 0.15, 0.15)):
    files = files[:]
    rng.shuffle(files)
    n = len(files)
    a, b = int(frac[0] * n), int((frac[0] + frac[1]) * n)
    return files[:a], files[a:b], files[b:]


class Command(BaseCommand):
    help = "Train the cattle / not-cattle gate on frozen ImageNet-MobileNetV2 features."

    def add_arguments(self, parser):
        parser.add_argument("--cattle-dir", required=True)
        parser.add_argument("--not-cattle-dir", required=True)
        parser.add_argument("--target-recall", type=float, default=core.TARGET_CATTLE_RECALL)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--min-not-cattle", type=int, default=150,
                            help="refuse to train with fewer non-cattle photos than this")

    def handle(self, *args, **o):
        from disease_detection.species_gate import ImageNetSpeciesGate, TRAINED_VIEW_IDX

        cattle = find_images(o["cattle_dir"])
        # group non-cattle by their first sub-folder so leaks can be reported per group
        not_cattle = find_images(o["not_cattle_dir"])
        if len(cattle) < 300:
            raise CommandError(f"only {len(cattle)} cattle photos found in {o['cattle_dir']}")
        if len(not_cattle) < o["min_not_cattle"]:
            raise CommandError(
                f"only {len(not_cattle)} non-cattle photos found (need >= {o['min_not_cattle']}). "
                "A gate trained on a handful of negatives will not generalise.")
        required = ["goat", "sheep", "buffalo", "camel"]
        present = {os.path.relpath(f, o["not_cattle_dir"]).split(os.sep)[0].lower() for f in not_cattle}
        missing = [g for g in required if g not in present]
        if missing:
            raise CommandError(
                f"--not-cattle-dir has no sub-folder(s) named: {', '.join(missing)}. "
                "Buffalo, goat, sheep and camel photos must all be present or those animals will leak through.")
        group_of = lambda f: os.path.relpath(f, o["not_cattle_dir"]).split(os.sep)[0]

        rng = random.Random(o["seed"])
        # split per group so every folder appears in every split
        sets = {"train": [], "val": [], "test": []}
        for f_list, label in ((cattle, 1),):
            for name, part in zip(sets, split(f_list, rng)):
                sets[name] += [(f, 1, "cattle") for f in part]
        groups = {}
        for f in not_cattle:
            groups.setdefault(group_of(f), []).append(f)
        for g, f_list in groups.items():
            for name, part in zip(sets, split(f_list, rng)):
                sets[name] += [(f, 0, g) for f in part]

        self.stdout.write("Loading ImageNet MobileNetV2 and extracting features ...")
        gate = ImageNetSpeciesGate()
        feats = {}
        for name, items in sets.items():
            X, y, g = [], [], []
            for i, (f, label, grp) in enumerate(items):
                try:
                    batch, _ = gate._views(f, indices=TRAINED_VIEW_IDX)
                    ft, _ = gate.features_and_logits(batch)
                except Exception as e:  # unreadable / truncated image
                    self.stdout.write(f"  skip {f}: {e}")
                    continue
                X.append(ft); y.append(label); g.append(grp)
                if (i + 1) % 500 == 0:
                    self.stdout.write(f"  {name}: {i + 1}/{len(items)}")
            feats[name] = (np.stack(X), np.array(y), np.array(g))  # X: (n_img, n_views, 1280)

        Xtr, ytr, _ = feats["train"]
        mean, std = core.fit_standardizer(Xtr.reshape(-1, core.FEATURE_DIM))
        # every view is its own training sample (cheap augmentation); the split is by image
        Xs = ((Xtr.reshape(-1, core.FEATURE_DIM) - mean) / std)
        ys = np.repeat(ytr, Xtr.shape[1])
        w, b = core.train_logreg(Xs, ys)

        def image_probs(name):
            X, y, g = feats[name]
            p = core.predict_prob(((X.reshape(-1, core.FEATURE_DIM) - mean) / std), w, b)
            return p.reshape(X.shape[0], X.shape[1]).mean(axis=1), y, g  # mean over views, like runtime

        pv, yv, _ = image_probs("val")
        thr, val_stats = core.calibrate_threshold(pv, yv, o["target_recall"])
        pt, yt, gt = image_probs("test")
        test_stats = core.summarize(pt, yt, thr)
        per_group = {
            grp: {"n": int((gt == grp).sum()), "accepted_as_cattle": round(float((pt[gt == grp] >= thr).mean()), 4)}
            for grp in sorted(set(gt)) if grp != "cattle"
        }
        report = {"validation": val_stats, "test": test_stats, "test_non_cattle_leak_by_group": per_group,
                  "n_images": {k: int(len(v[1])) for k, v in feats.items()}, "target_cattle_recall": o["target_recall"]}

        out = core.default_model_path()
        core.save_model(out, w, b, mean, std, thr, report)
        with open(os.path.join(os.path.dirname(out), "cattle_gate_report.json"), "w") as fh:
            json.dump(report, fh, indent=2)

        self.stdout.write(self.style.SUCCESS(f"Saved {out}"))
        self.stdout.write(json.dumps(report, indent=2))
        leak = test_stats["non_cattle_false_accept_rate"]
        if test_stats["cattle_recall"] < 0.98 or leak > 0.02:
            self.stdout.write(self.style.WARNING(
                "\nNot ready to deploy: want cattle_recall >= 0.98 and non-cattle leak <= 0.02 on the TEST split. "
                "Add more photos for the leaking groups above and re-run."))
