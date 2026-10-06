# Disease Detection Model — Training Methodology

This documents how `disease_detection/model_data/torch_v1/mobilenetv2_disease_v1.pt`
was produced, so it can be reproduced, audited, or retrained with more data.
The full numbers referenced below live in
`disease_detection/model_data/torch_v1/training_report.json`, generated
automatically by the training run itself — nothing in this document is
hand-typed from memory.

## Result summary

On a held-out test set (968 images, 15% of the deduplicated dataset,
touched by nothing else — not training, not validation, not threshold
selection):

| | Precision | Recall | F1 |
|---|---|---|---|
| Healthy | 95.3% | 95.5% | 0.954 |
| LSD | 96.7% | 94.6% | 0.957 |
| FMD | 91.6% | **97.0%** | 0.942 |

Overall accuracy 95.35%, macro F1 0.951. FMD recall (97.0%) is the number
we optimized for reading, not just accuracy — missing a genuinely sick
animal is the costly error for a screening tool, more so than a false
positive that a vet consultation would catch anyway.

Confidence threshold: **0.70**, chosen on the validation set only (never
the test set) — the lowest threshold at which accuracy on kept
(above-threshold) predictions reached 97%. Below it, the result is
INCONCLUSIVE rather than the top class.

## Dataset

No single public dataset was usable — the scope document's originally
cited Kaggle sources (500ish LSD images, and a small FMD set) weren't
enough on their own, particularly for FMD. What actually went into
training was assembled from multiple public sources and *deliberately
deduplicated*, because several of them turned out to be re-exports of
the same underlying photos at different resolutions/compression:

1. Combined every image source (roughly 9,300 raw images across LSD,
   FMD, and healthy-cattle sets).
2. Removed exact/near-duplicates via perceptual hashing (phash), in two
   passes — an exact-hash pass, then a Hamming-distance clustering pass
   to catch burst-capture near-duplicates (same animal, slightly
   different crop/angle) that phash alone doesn't merge. This is why the
   dataset count is 6,457, not 9,313 — leaving duplicates in would have
   let the same photo appear in both train and test, silently inflating
   the reported accuracy.
3. One candidate source (roughly 900 additional "lumpy cow" images) was
   excluded entirely after manual spot-checking found it mixed genuine
   lesion photos with irrelevant/mislabeled ones — including at least
   one image traceable to a stock-photo site (visible watermark), and
   several showing no visible symptoms of any kind. A noisy-labeled
   source doesn't average out; it teaches the model wrong patterns and
   makes the final accuracy number unreliable in either direction. Better
   to train on less data with correct labels than more data with
   uncertain ones.

Final class balance: 2,840 healthy / 2,720 LSD / 897 FMD. Split
stratified 70/15/15 (train/val/test) by class.

## Architecture

MobileNetV2 (width multiplier 1.0), via the
[pytorchcv](https://github.com/osmr/pytorchcv) implementation — see
`disease_detection/vendor/pytorchcv_min/NOTICE.md` for why the
architecture code is vendored (4 files, MIT-licensed, unmodified) rather
than depending on the full `pytorchcv` package.

Pretrained ImageNet backbone (SHA1-verified against pytorchcv's own
published checksum: `13a021bca5b679b76156829743f7182da42e8bb6`), fine-tuned
with the backbone's early stages frozen and only `stage5` +
`final_block` + a newly-initialized 3-class classifier head trained.
Input resolution 160×160 (see "Constraints" below for why not 224).

## Training

- AdamW, lr 1e-3, weight decay 1e-4
- Class-weighted cross-entropy (inverse frequency) — FMD is the minority
  class by a wide margin (897 vs ~2,800), and an unweighted loss would
  quietly under-serve exactly the class recall matters most for
- Augmentation: horizontal flip, ±15° rotation, brightness/contrast
  jitter, random crop — all applied on top of a once-only decode+resize
  cache (see "Constraints") rather than re-decoding JPEGs every epoch
- Early stopping on validation macro-F1, patience 4 epochs, max 20
- Ran 17 epochs; best checkpoint (used for the shipped model) was epoch
  12 (val macro F1 0.953), training continued 4 more epochs without
  improving before stopping

## Reproducing / retraining with more data

1. Gather more labeled images, especially FMD — it's still the smallest
   class and the one most sensitive to more real examples. Real
   Pakistani-market phone photos would likely help more than another
   Western/Kaggle-style dataset, since none of the current sources are
   Pakistan-specific.
2. Run the same dedup methodology (phash exact + near-duplicate
   clustering) across old + new images combined, not just the new batch
   — otherwise a new source that re-exports an old one reintroduces
   train/test leakage.
3. Re-run the training script (same repo, same hyperparameters as
   above) against the updated dataset.
4. Re-run threshold calibration on the validation set — don't reuse
   0.70 blindly if the dataset composition changed meaningfully.
5. Compare the new `training_report.json` against the one already in
   the repo before replacing the shipped model — a retrain that reduces
   FMD recall specifically should be treated as a regression even if
   overall accuracy goes up.

## Constraints specific to the environment this was trained in

These do **not** apply to a normal deployment — noted here only so the
unusual-looking choices below (why torch needed manual CUDA package
pinning, why input resolution is 160 not 224, why there's an image
cache step) have a documented reason rather than looking arbitrary:

- **Single CPU core, ~4GB RAM, restricted network egress** (only a
  fixed allowlist of domains, no `download.pytorch.org`, no
  `storage.googleapis.com`, no Kaggle). This is what made getting real
  ImageNet-pretrained weights working non-trivial — see `torch==2.2.2`'s
  comment in `requirements.txt`. A normal host doing `pip install torch`
  with full internet access does not hit any of this.
- **160×160 input** instead of MobileNetV2's usual 224×224 — chosen
  after timing real batches on the single-core training machine; the
  accuracy difference at this resolution for a lesion-visibility task
  was judged worth the roughly 2x training speed gain. Worth
  re-evaluating at 224 if retraining somewhere with more CPU headroom.
- **Image caching step** (decode + resize once to a 200×200 numpy array,
  cached to disk) before training — plain JPEG decoding was the actual
  bottleneck (not model compute) on a single core; augmentation runs on
  the cached array, not by re-reading the original file, every epoch.
- **Training ran as many short (~4 minute) resumable chunks**, not one
  continuous process — the training sandbox killed any single command
  after 300 seconds and did not preserve background processes between
  separate tool invocations. The training script
  (`train2.py`/checkpoint state) was written to check-point at the batch
  level specifically because of this constraint, not because it's
  generally good practice — though it doesn't hurt.

None of the above affects the validity of the reported test-set numbers
— the dataset, the held-out test set, and the evaluation methodology are
the same regardless of what hardware did the arithmetic.
