"""Filtering and aggregation over the JSONB rows.

All of this runs in Postgres — we never pull rows into Python just to add them
up. Column names come from user CSVs, so they are always passed through
KeyTextTransform rather than interpolated into a `data__<name>` lookup path.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db.models import Avg, Count, FloatField, Max, Min, Sum, TextField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, Substr

from .ingest import CATEGORICAL, DATETIME, NUMERIC

TOP_VALUES_LIMIT = 10
GRANULARITY_WIDTHS = {"day": 10, "month": 7}


def text_of(column):
    return Cast(KeyTextTransform(column, "data"), TextField())


def number_of(column):
    return Cast(KeyTextTransform(column, "data"), FloatField())


def _parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


@dataclass
class RowFilters:
    date_column: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    category_column: str | None = None
    category: str | None = None

    @classmethod
    def from_params(cls, dataset, params):
        date_column = params.get("date_column") or dataset.default_date_column()
        if dataset.column_type(date_column) != DATETIME:
            date_column = None

        category_column = (
            params.get("category_column") or dataset.default_category_column()
        )
        if dataset.column_type(category_column) != CATEGORICAL:
            category_column = None

        return cls(
            date_column=date_column,
            date_from=_parse_date(params.get("date_from")),
            date_to=_parse_date(params.get("date_to")),
            category_column=category_column,
            category=(params.get("category") or "").strip() or None,
        )

    def apply(self, queryset):
        if self.date_column and (self.date_from or self.date_to):
            queryset = queryset.annotate(_when=text_of(self.date_column))
            if self.date_from:
                queryset = queryset.filter(_when__gte=f"{self.date_from}T00:00:00")
            if self.date_to:
                # Stored values carry a time component, so the upper bound is
                # exclusive on the following midnight to keep date_to inclusive.
                end = self.date_to + timedelta(days=1)
                queryset = queryset.filter(_when__lt=f"{end}T00:00:00")

        if self.category_column and self.category:
            queryset = queryset.annotate(_category=text_of(self.category_column))
            queryset = queryset.filter(_category=self.category)

        return queryset

    def as_dict(self):
        return {
            "date_column": self.date_column,
            "date_from": self.date_from.isoformat() if self.date_from else None,
            "date_to": self.date_to.isoformat() if self.date_to else None,
            "category_column": self.category_column,
            "category": self.category,
        }


def rows_for(dataset, filters):
    return filters.apply(dataset.rows.all())


def numeric_stats(queryset, columns):
    """min/max/mean/filled for every numeric column in one round trip."""
    if not columns:
        return {}

    aggregates = {}
    for position, name in enumerate(columns):
        value = number_of(name)
        aggregates[f"c{position}_min"] = Min(value)
        aggregates[f"c{position}_max"] = Max(value)
        aggregates[f"c{position}_mean"] = Avg(value)
        aggregates[f"c{position}_filled"] = Count(value)

    result = queryset.aggregate(**aggregates)
    return {
        name: {
            "min": result[f"c{position}_min"],
            "max": result[f"c{position}_max"],
            "mean": result[f"c{position}_mean"],
            "filled": result[f"c{position}_filled"],
        }
        for position, name in enumerate(columns)
    }


def top_values(queryset, column, limit=TOP_VALUES_LIMIT):
    counts = (
        queryset.annotate(value=text_of(column))
        .exclude(value=None)
        .values("value")
        .annotate(count=Count("id"))
        .order_by("-count", "value")[:limit]
    )
    return [{"value": row["value"], "count": row["count"]} for row in counts]


def summarize(dataset, filters):
    queryset = rows_for(dataset, filters)
    total = queryset.count()
    numeric = numeric_stats(queryset, dataset.columns_of_type(NUMERIC))

    columns = []
    for column in dataset.column_schema:
        entry = {"name": column["name"], "type": column["type"]}
        if column["type"] == NUMERIC:
            entry.update(numeric.get(column["name"], {}))
        elif column["type"] == CATEGORICAL:
            entry["top_values"] = top_values(queryset, column["name"], limit=5)
        columns.append(entry)

    return {"row_count": total, "columns": columns}


def time_series(dataset, filters, value_column=None, granularity="day"):
    """Rows (and optionally a summed value) bucketed by date.

    The stored timestamps are ISO-8601, so slicing the first 10 or 7 characters
    gives a day or month bucket without any timezone conversion.
    """
    if not filters.date_column:
        return {"buckets": [], "value_column": None}

    width = GRANULARITY_WIDTHS.get(granularity, 10)
    queryset = rows_for(dataset, filters).annotate(
        bucket=Substr(text_of(filters.date_column), 1, width)
    )

    annotations = {"count": Count("id")}
    if value_column and dataset.column_type(value_column) == NUMERIC:
        annotations["total"] = Sum(number_of(value_column))
    else:
        value_column = None

    buckets = (
        queryset.exclude(bucket=None)
        .values("bucket")
        .annotate(**annotations)
        .order_by("bucket")
    )
    return {"buckets": list(buckets), "value_column": value_column}


def category_breakdown(dataset, filters, column=None, value_column=None):
    column = column or filters.category_column
    if not column or dataset.column_type(column) != CATEGORICAL:
        return {"column": None, "slices": [], "value_column": None}

    queryset = rows_for(dataset, filters).annotate(label=text_of(column))
    annotations = {"count": Count("id")}
    if value_column and dataset.column_type(value_column) == NUMERIC:
        annotations["total"] = Sum(number_of(value_column))
    else:
        value_column = None

    order = "-total" if value_column else "-count"
    slices = (
        queryset.exclude(label=None)
        .values("label")
        .annotate(**annotations)
        .order_by(order, "label")[:TOP_VALUES_LIMIT]
    )
    return {
        "column": column,
        "slices": list(slices),
        "value_column": value_column,
    }


def distinct_values(dataset, column, limit=200):
    if not column:
        return []
    values = (
        dataset.rows.annotate(value=text_of(column))
        .exclude(value=None)
        .values_list("value", flat=True)
        .distinct()
        .order_by("value")[:limit]
    )
    return list(values)
