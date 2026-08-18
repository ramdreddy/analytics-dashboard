from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError

ALLOWED_SUFFIXES = {".csv", ".txt"}


def validate_upload(upload):
    suffix = Path(upload.name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValidationError("Only .csv files are supported.")
    if upload.size == 0:
        raise ValidationError("That file is empty.")
    if upload.size > settings.MAX_UPLOAD_BYTES:
        limit_mb = settings.MAX_UPLOAD_BYTES // (1024 * 1024)
        raise ValidationError(f"Files must be smaller than {limit_mb} MB.")
    return upload
