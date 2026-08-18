import pytest
from django.test import Client

from .conftest import SAMPLE_CSV, upload_file


@pytest.fixture
def web(user):
    client = Client()
    client.force_login(user)
    return client


def test_upload_through_the_web_form_redirects_to_the_dashboard(web):
    response = web.post(
        "/", {"file": upload_file(SAMPLE_CSV), "name": "Sales"}, follow=True
    )
    assert response.status_code == 200
    assert b"Column summary" in response.content


def test_dashboard_renders_charts_and_filters(web, dataset):
    response = web.get(f"/datasets/{dataset.pk}/")
    body = response.content.decode()
    assert 'id="chart-data"' in body
    assert "chart-series" in body
    assert "region" in body


def test_filter_panel_returns_a_partial(web, dataset):
    response = web.get(
        f"/datasets/{dataset.pk}/panel/", {"category": "North"}
    )
    assert response.status_code == 200
    assert b"<html" not in response.content
    assert b"2" in response.content


def test_status_partial_swaps_in_the_dashboard_once_ready(web, dataset):
    response = web.get(f"/datasets/{dataset.pk}/status/")
    assert b"Column summary" in response.content


def test_delete_from_the_web_removes_it(web, dataset):
    response = web.post(f"/datasets/{dataset.pk}/delete/", follow=True)
    assert response.status_code == 200
    assert b"Nothing here yet" in response.content


def test_anonymous_visitors_are_sent_to_the_login_page(db):
    response = Client().get("/")
    assert response.status_code == 302
    assert "/accounts/login/" in response["Location"]


def test_you_cannot_open_someone_elses_dataset(dataset, django_user_model):
    stranger = Client()
    user = django_user_model.objects.create_user("mallory", password="x" * 12)
    stranger.force_login(user)
    assert stranger.get(f"/datasets/{dataset.pk}/").status_code == 404
