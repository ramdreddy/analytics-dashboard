from rest_framework import serializers

from .models import Dataset
from .validators import validate_upload


class DatasetSerializer(serializers.ModelSerializer):
    class Meta:
        model = Dataset
        fields = [
            "id",
            "name",
            "original_filename",
            "status",
            "uploaded_at",
            "row_count",
            "column_schema",
            "error_message",
        ]
        read_only_fields = fields


class DatasetUploadSerializer(serializers.Serializer):
    file = serializers.FileField(validators=[validate_upload])
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)
