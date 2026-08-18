import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from config.celery import app as celery_app
from datasets.services import create_dataset

SAMPLE_CSV = """order_date,region,revenue,units,note
2024-01-01,North,100,1,alpha
2024-01-02,South,200,2,beta
2024-01-03,North,300,3,gamma
2024-01-04,East,400,4,delta
2024-01-05,South,500,5,epsilon
"""


@pytest.fixture(autouse=True)
def eager_celery(settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    celery_app.conf.task_always_eager = True
    yield
    celery_app.conf.task_always_eager = False


@pytest.fixture(autouse=True)
def isolated_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def user(db):
    return User.objects.create_user("analyst", password="hunter2hunter2")


@pytest.fixture
def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def upload_file(content=SAMPLE_CSV, name="sales.csv"):
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, content.encode(), content_type="text/csv")


@pytest.fixture
def dataset(user):
    dataset = create_dataset(user, upload_file(), "Sales")
    dataset.refresh_from_db()
    return dataset
