from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from . import query
from .models import Dataset
from .serializers import DatasetSerializer, DatasetUploadSerializer
from .services import create_dataset

MAX_ROW_PAGE = 500
DEFAULT_ROW_PAGE = 50


class DatasetViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = DatasetSerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        return Dataset.objects.filter(owner=self.request.user)

    def create(self, request, *args, **kwargs):
        upload = DatasetUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)

        dataset = create_dataset(
            request.user,
            upload.validated_data["file"],
            upload.validated_data.get("name", ""),
        )
        return Response(
            DatasetSerializer(dataset).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True)
    def summary(self, request, pk=None):
        dataset = self.get_object()
        filters = query.RowFilters.from_params(dataset, request.query_params)
        payload = query.summarize(dataset, filters)
        payload["filters"] = filters.as_dict()
        payload["total_rows"] = dataset.row_count
        return Response(payload)

    @action(detail=True)
    def rows(self, request, pk=None):
        dataset = self.get_object()
        filters = query.RowFilters.from_params(dataset, request.query_params)
        queryset = query.rows_for(dataset, filters).order_by("id")

        limit = _bounded_int(
            request.query_params.get("limit"), DEFAULT_ROW_PAGE, 1, MAX_ROW_PAGE
        )
        offset = _bounded_int(request.query_params.get("offset"), 0, 0, None)
        total = queryset.count()
        page = queryset[offset : offset + limit]

        return Response(
            {
                "count": total,
                "limit": limit,
                "offset": offset,
                "filters": filters.as_dict(),
                "results": [{"id": row.id, **row.data} for row in page],
            }
        )

    @action(detail=True)
    def charts(self, request, pk=None):
        """Data behind the two dashboard charts."""
        dataset = self.get_object()
        filters = query.RowFilters.from_params(dataset, request.query_params)
        value_column = request.query_params.get("value_column")
        granularity = request.query_params.get("granularity", "day")
        return Response(
            {
                "time_series": query.time_series(
                    dataset, filters, value_column, granularity
                ),
                "breakdown": query.category_breakdown(
                    dataset, filters, value_column=value_column
                ),
                "filters": filters.as_dict(),
            }
        )


def _bounded_int(raw, default, minimum, maximum):
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    value = max(value, minimum)
    return min(value, maximum) if maximum is not None else value
