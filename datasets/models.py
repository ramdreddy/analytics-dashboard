from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import models


def upload_path(instance, filename):
    return f"uploads/{instance.owner_id}/{filename}"


class Dataset(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="datasets"
    )
    name = models.CharField(max_length=120)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(upload_to=upload_path)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    uploaded_at = models.DateTimeField(auto_now_add=True)
    row_count = models.PositiveIntegerField(default=0)
    # [{"name": "revenue", "type": "numeric"}, ...] — see datasets.ingest
    column_schema = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.name

    @property
    def is_ready(self):
        return self.status == self.Status.READY

    def columns_of_type(self, column_type):
        return [c["name"] for c in self.column_schema if c["type"] == column_type]

    def column_type(self, name):
        for column in self.column_schema:
            if column["name"] == name:
                return column["type"]
        return None

    def default_date_column(self):
        return next(iter(self.columns_of_type("datetime")), None)

    def default_category_column(self):
        return next(iter(self.columns_of_type("categorical")), None)


class DatasetRow(models.Model):
    dataset = models.ForeignKey(
        Dataset, on_delete=models.CASCADE, related_name="rows"
    )
    data = models.JSONField()

    class Meta:
        indexes = [
            GinIndex(fields=["data"], name="datasetrow_data_gin"),
            models.Index(fields=["dataset", "id"]),
        ]

    def __str__(self):
        return f"row {self.pk} of dataset {self.dataset_id}"
