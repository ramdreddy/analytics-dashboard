from datasets.models import Dataset
from datasets.tasks import ingest_dataset

from .conftest import upload_file


def test_upload_is_ingested_end_to_end(dataset):
    dataset.refresh_from_db()
    assert dataset.status == Dataset.Status.READY
    assert dataset.row_count == 5
    assert dataset.rows.count() == 5
    assert dataset.default_date_column() == "order_date"
    assert dataset.default_category_column() == "region"


def test_rows_are_stored_keyed_by_column_name(dataset):
    first = dataset.rows.order_by("id").first()
    assert first.data["region"] == "North"
    assert first.data["revenue"] == 100
    assert first.data["order_date"] == "2024-01-01T00:00:00"


def test_bad_csv_marks_the_dataset_failed(user):
    from datasets.services import create_dataset

    dataset = create_dataset(user, upload_file("", "empty.csv"), "Empty")
    dataset.refresh_from_db()
    assert dataset.status == Dataset.Status.FAILED
    assert dataset.error_message
    assert dataset.rows.count() == 0


def test_reingesting_replaces_previous_rows(dataset):
    ingest_dataset(dataset.pk)
    dataset.refresh_from_db()
    assert dataset.rows.count() == 5


def test_task_ignores_a_deleted_dataset(db):
    assert ingest_dataset(999999) is None
