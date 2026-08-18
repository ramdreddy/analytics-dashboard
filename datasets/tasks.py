import logging

from celery import shared_task
from django.conf import settings
from django.db import transaction

from .ingest import IngestError, parse
from .models import Dataset, DatasetRow

logger = logging.getLogger(__name__)

BULK_BATCH_SIZE = 2000


@shared_task
def ingest_dataset(dataset_id):
    """Parse an uploaded CSV and load it into DatasetRow.

    Any failure is recorded on the Dataset itself so the UI can show the user
    what went wrong instead of leaving the upload stuck on "processing".
    """
    dataset = Dataset.objects.filter(pk=dataset_id).first()
    if dataset is None:
        logger.warning("ingest_dataset called for missing dataset %s", dataset_id)
        return

    Dataset.objects.filter(pk=dataset.pk).update(
        status=Dataset.Status.PROCESSING, error_message=""
    )

    try:
        with dataset.file.open("rb") as handle:
            schema, records = parse(handle, settings.MAX_ROWS_PER_DATASET)
    except IngestError as exc:
        return _fail(dataset, str(exc))
    except Exception as exc:  # noqa: BLE001 - surfaced to the user, then logged
        logger.exception("Ingestion failed for dataset %s", dataset.pk)
        return _fail(dataset, f"Unexpected error while reading the file: {exc}")

    with transaction.atomic():
        dataset.rows.all().delete()
        DatasetRow.objects.bulk_create(
            (DatasetRow(dataset=dataset, data=record) for record in records),
            batch_size=BULK_BATCH_SIZE,
        )
        Dataset.objects.filter(pk=dataset.pk).update(
            status=Dataset.Status.READY,
            column_schema=schema,
            row_count=len(records),
            error_message="",
        )

    logger.info("Ingested %s rows for dataset %s", len(records), dataset.pk)
    return len(records)


def _fail(dataset, message):
    Dataset.objects.filter(pk=dataset.pk).update(
        status=Dataset.Status.FAILED, error_message=message, row_count=0
    )
