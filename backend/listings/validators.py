from django.core.exceptions import ValidationError

MAX_VIDEO_SIZE_MB = 50
ALLOWED_VIDEO_EXTENSIONS = ("mp4", "mov", "webm")


def validate_video_file(file):
    ext = file.name.rsplit(".", 1)[-1].lower() if "." in file.name else ""
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValidationError(
            f"Unsupported video format '.{ext}'. Allowed formats: {', '.join(ALLOWED_VIDEO_EXTENSIONS)}."
        )
    if file.size > MAX_VIDEO_SIZE_MB * 1024 * 1024:
        raise ValidationError(f"Video file is too large. Maximum size is {MAX_VIDEO_SIZE_MB}MB.")
