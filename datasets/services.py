from pathlib import Path

from .models import Dataset
from .tasks import ingest_dataset


def create_dataset(owner, upload, name=""):
    """Store the upload and hand parsing off to Celery."""
    dataset = Dataset.objects.create(
        owner=owner,
        name=(name or Path(upload.name).stem)[:120],
        original_filename=upload.name[:255],
        file=upload,
    )
    ingest_dataset.delay(dataset.pk)
    return dataset
