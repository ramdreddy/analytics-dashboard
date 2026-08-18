from datasets.models import Dataset


def test_schema_helpers_pick_sensible_defaults(dataset):
    assert dataset.columns_of_type("numeric") == ["revenue", "units"]
    assert dataset.column_type("region") == "categorical"
    assert dataset.column_type("nope") is None
    assert dataset.default_date_column() == "order_date"
    assert dataset.default_category_column() == "region"


def test_a_dataset_without_a_schema_has_no_defaults(user):
    empty = Dataset.objects.create(
        owner=user, name="Empty", original_filename="empty.csv"
    )
    assert empty.default_date_column() is None
    assert empty.default_category_column() is None
    assert not empty.is_ready


def test_deleting_a_dataset_takes_its_rows_with_it(dataset):
    from datasets.models import DatasetRow

    dataset.delete()
    assert DatasetRow.objects.count() == 0
