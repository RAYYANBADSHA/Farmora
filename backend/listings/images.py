"""
Listing photo processing — every upload is re-encoded before it's stored.

1. Size: phone photos are 3-12 MB. Stored as-is, a listing page costs a
   rural buyer on 3G tens of seconds and real money in data. Full images
   are capped at FULL_MAX_PX on the long edge; browse grids use a
   THUMB_MAX_PX copy.
2. Privacy: phone photos carry EXIF metadata, often including the exact
   GPS position of the farm. Re-encoding drops all of it.
3. Orientation: EXIF rotation is applied first, so photos don't show up
   sideways once that metadata is gone.
"""

import io
import os

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_IMAGES = 10
MAX_UPLOAD_MB = 10
FULL_MAX_PX = 1600
THUMB_MAX_PX = 480
JPEG_QUALITY = 85


def _encode(image, max_px, name):
    copy = image.copy()
    copy.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    return ContentFile(buffer.getvalue(), name=name)


def process_listing_image(uploaded):
    """Returns (full, thumbnail) as JPEG ContentFiles."""
    uploaded.seek(0)
    with Image.open(uploaded) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    stem = os.path.splitext(os.path.basename(uploaded.name))[0][:60] or "photo"
    return _encode(image, FULL_MAX_PX, f"{stem}.jpg"), _encode(image, THUMB_MAX_PX, f"{stem}_thumb.jpg")
