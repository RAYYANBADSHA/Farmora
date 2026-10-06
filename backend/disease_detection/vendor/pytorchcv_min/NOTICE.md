# Vendored code notice

The files in this directory (`mobilenetv2.py`, `common/conv.py`,
`common/activ.py`, `common/norm.py`) are copied, unmodified, from the
[pytorchcv](https://github.com/osmr/pytorchcv) project by Oleg Sémery,
MIT licensed.

## Why vendored instead of `pip install pytorchcv`

`pytorchcv`'s top-level `model_provider` module eagerly imports every
model in its ~500-model zoo on import — including a few (e.g.
`propainter_rfc`) that hard-require `torchvision`, which this project
does not otherwise depend on. Importing the full package just to use
one architecture pulled in a dependency we don't need and, in the build
sandbox used to train this model, broke the import entirely.

This directory contains only the four files needed for MobileNetV2
(`mobilenetv2_w1`) itself and its shared `conv`/`activ`/`norm` building
blocks, with their original relative-import structure preserved so the
architecture is byte-for-byte identical to upstream — this matters
because `disease_detection/model_data/torch_v1/mobilenetv2_disease_v1.pt`
is a state dict trained against this exact architecture; any structural
drift would break weight loading silently (wrong shapes) or loudly
(missing/unexpected keys).

## License

MIT License — Copyright (c) 2018 Oleg Sémery. See the upstream repository
for the full license text.

## Updating

If `pytorchcv` releases a fix upstream, these files can be re-copied
from `pytorchcv/models/mobilenetv2.py` and
`pytorchcv/models/common/{conv,activ,norm}.py` — same procedure, no
other code in this app needs to change.
