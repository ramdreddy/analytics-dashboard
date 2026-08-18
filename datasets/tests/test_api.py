from rest_framework.test import APIClient

from datasets.models import Dataset

from .conftest import upload_file


def test_upload_creates_a_dataset_and_ingests_it(client):
    response = client.post(
        "/api/datasets/", {"file": upload_file(), "name": "Q1"}, format="multipart"
    )
    assert response.status_code == 201
    assert response.data["name"] == "Q1"

    dataset = Dataset.objects.get(pk=response.data["id"])
    assert dataset.status == Dataset.Status.READY
    assert dataset.row_count == 5


def test_non_csv_uploads_are_rejected(client):
    response = client.post(
        "/api/datasets/",
        {"file": upload_file("nope", "notes.pdf")},
        format="multipart",
    )
    assert response.status_code == 400
    assert "file" in response.data


def test_oversized_uploads_are_rejected(client, settings):
    settings.MAX_UPLOAD_BYTES = 10
    response = client.post(
        "/api/datasets/", {"file": upload_file()}, format="multipart"
    )
    assert response.status_code == 400


def test_datasets_are_scoped_to_their_owner(client, dataset, django_user_model):
    stranger = APIClient()
    stranger.force_authenticate(
        django_user_model.objects.create_user("mallory", password="x" * 12)
    )

    assert [d["id"] for d in client.get("/api/datasets/").data] == [dataset.pk]
    assert stranger.get("/api/datasets/").data == []
    assert stranger.get(f"/api/datasets/{dataset.pk}/").status_code == 404


def test_detail_exposes_the_inferred_schema(client, dataset):
    response = client.get(f"/api/datasets/{dataset.pk}/")
    types = {c["name"]: c["type"] for c in response.data["column_schema"]}
    assert types["order_date"] == "datetime"
    assert types["revenue"] == "numeric"


def test_summary_endpoint_returns_column_stats(client, dataset):
    response = client.get(f"/api/datasets/{dataset.pk}/summary/")
    assert response.status_code == 200
    assert response.data["row_count"] == 5
    revenue = next(
        c for c in response.data["columns"] if c["name"] == "revenue"
    )
    assert (revenue["min"], revenue["mean"], revenue["max"]) == (100, 300, 500)


def test_summary_honours_filters(client, dataset):
    response = client.get(
        f"/api/datasets/{dataset.pk}/summary/",
        {"date_from": "2024-01-03", "date_to": "2024-01-05"},
    )
    assert response.data["row_count"] == 3
    assert response.data["filters"]["date_from"] == "2024-01-03"


def test_rows_endpoint_paginates(client, dataset):
    response = client.get(
        f"/api/datasets/{dataset.pk}/rows/", {"limit": 2, "offset": 1}
    )
    assert response.data["count"] == 5
    assert len(response.data["results"]) == 2
    assert response.data["results"][0]["region"] == "South"


def test_rows_endpoint_filters_by_category(client, dataset):
    response = client.get(f"/api/datasets/{dataset.pk}/rows/", {"category": "North"})
    assert response.data["count"] == 2
    assert {r["region"] for r in response.data["results"]} == {"North"}


def test_charts_endpoint_returns_both_series(client, dataset):
    response = client.get(
        f"/api/datasets/{dataset.pk}/charts/", {"value_column": "revenue"}
    )
    assert len(response.data["time_series"]["buckets"]) == 5
    assert response.data["breakdown"]["column"] == "region"


def test_delete_removes_the_dataset_and_its_rows(client, dataset):
    assert client.delete(f"/api/datasets/{dataset.pk}/").status_code == 204
    assert not Dataset.objects.filter(pk=dataset.pk).exists()


def test_api_requires_authentication(db):
    assert APIClient().get("/api/datasets/").status_code in (401, 403)
