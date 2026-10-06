# Species gate model — third-party notice

`yolox_s.onnx` is the **YOLOX-S** COCO object detector from the YOLOX
project (Megvii), licensed **Apache License 2.0**
(https://github.com/Megvii-BaseDetection/YOLOX).

- Downloaded unmodified from the project's GitHub release `0.1.1rc0`:
  `https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx`
- SHA-256: `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`

It is used ONLY by `disease_detection/species_gate.py`, to ask one
question about an uploaded photo: "is there a cow in this picture?"
(COCO class 19). It is not used for disease classification.

The gate also reuses the ImageNet-pretrained MobileNetV2 backbone that is
already shipped at `../torch_v1/imagenet_backbone_mobilenetv2_w1.pth`
(including its original 1000-class head, which knows ox / water buffalo /
bison and other hoofed animals).
