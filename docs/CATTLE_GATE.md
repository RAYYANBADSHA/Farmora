# Cattle gate — keeping non-cow photos away from the disease model

**No Google Vision needed.** The cow gate runs fully offline inside the backend.
Vision is an optional extra (`DISEASE_USE_GOOGLE_VISION=True` *and* a key); by default
it is off, so an API outage / missing internet can't block or mis-screen anything.

**Two locks on the model's front door**
1. `quality.py` runs the gate first → friendly "Not Screened" result.
2. `classifier.py` guards every classifier's `predict()` with the same gate → even code that
   forgets the quality step (or a future caller) cannot run the model on a non-cow photo.
If the gate itself cannot run, the photo is rejected (fails closed).

**Cows only, no dropdown.** The Health Center no longer asks for a species. The photo itself is
verified to be a cow; goat, sheep, camel, buffalo, dog, cat, people, furniture and objects are all
"Not Screened" and never reach the model. (`animal_type` remains an optional API field, default COW.)

Settings: `DISEASE_SPECIES_GATE_ENABLED` (default on), `DISEASE_SPECIES_GATE_MIN_CATTLE`
(default 0.15; used only by the ImageNet-rules fallback — the trained gate has its own calibrated threshold).

The disease model only knows Healthy / LSD / FMD, so it answers confidently
for *any* photo (measured: goat → Healthy 99.99 %, human feet → FMD 99.93 %).
Two layers now sit in front of it (`disease_detection/species_gate.py`,
called from `quality.py` before the classifier):

1. **Trained gate (permanent)** — `model_data/torch_v1/cattle_gate_v1.npz`.
   A small logistic head on the frozen ImageNet-MobileNetV2 features, trained
   on *your* cattle photos (incl. lesion / hoof / mouth close-ups) vs.
   non-cattle photos. Authoritative when the file exists.
2. **ImageNet rules (fallback)** — used only while the `.npz` does not exist.
   Hand-tuned on a handful of photos; cannot separate a goat from a cow-hoof
   close-up, which is why layer 1 exists.

If the `.npz` exists but is corrupt, every photo is rejected
(`species_check_unavailable`) rather than passed — the gate fails closed.

## Build the trained gate

```
python manage.py train_cattle_gate \
    --cattle-dir /data/cattle_images        # healthy/ lsd/ fmd/ (recursive)
    --not-cattle-dir /data/not_cattle       # one sub-folder per group, see below
```

`not_cattle/` layout (≥ 300 photos for each major group; hard negatives matter most):

```
goat/  sheep/  camel/  horse_donkey/  dog_cat/  wild_animals/
person_face/  person_body/  feet_hands_skin/  objects_scenes/
buffalo/        <- REQUIRED: buffalo are out of scope and must be rejected
```

Public sources: Open Images (goat, sheep, camel, horse, dog, human face/foot/hand),
COCO (sheep, horse, dog, cat, person), your own phone photos of local goats/sheep.
Collect them yourself; check licences.

The command prints, on a held-out TEST split it never trained or tuned on:
cattle recall, non-cattle false-accept rate, and the leak rate **per folder**.
Deploy when cattle recall ≥ 0.98 and non-cattle leak ≤ 0.02. If `goat` leaks,
add more goat photos and re-run. Report is saved to `cattle_gate_report.json`.

Check any folder of photos with:
`python manage.py check_species_gate --dir /some/photos` (shows mode, probability, threshold).

## Re-train when
- you add new species/breeds to the cattle set,
- someone reports a non-cow photo that got through (add it to `not_cattle/` — in the
  right sub-folder — and re-train),
- the cattle recall in production drops (real cows being rejected).
