from datasets import query


def filters(dataset, **params):
    return query.RowFilters.from_params(dataset, params)


def stats_for(dataset, column, **params):
    summary = query.summarize(dataset, filters(dataset, **params))
    return next(c for c in summary["columns"] if c["name"] == column)


def test_numeric_summary_math(dataset):
    revenue = stats_for(dataset, "revenue")
    assert revenue["min"] == 100
    assert revenue["max"] == 500
    assert revenue["mean"] == 300
    assert revenue["filled"] == 5


def test_date_range_is_inclusive_on_both_ends(dataset):
    revenue = stats_for(
        dataset, "revenue", date_from="2024-01-02", date_to="2024-01-04"
    )
    assert (revenue["min"], revenue["max"], revenue["mean"]) == (200, 400, 300)


def test_category_filter_narrows_the_summary(dataset):
    summary = query.summarize(dataset, filters(dataset, category="North"))
    assert summary["row_count"] == 2
    revenue = next(c for c in summary["columns"] if c["name"] == "revenue")
    assert revenue["mean"] == 200


def test_categorical_top_values_are_ranked(dataset):
    region = stats_for(dataset, "region")
    assert region["top_values"][0] == {"value": "North", "count": 2}


def test_time_series_buckets_by_day_and_month(dataset):
    daily = query.time_series(dataset, filters(dataset), "revenue", "day")
    assert [b["bucket"] for b in daily["buckets"]] == [
        "2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"
    ]
    assert daily["buckets"][0]["total"] == 100

    monthly = query.time_series(dataset, filters(dataset), "revenue", "month")
    assert monthly["buckets"] == [{"bucket": "2024-01", "count": 5, "total": 1500}]


def test_breakdown_sums_the_measure_per_category(dataset):
    breakdown = query.category_breakdown(
        dataset, filters(dataset), value_column="revenue"
    )
    assert breakdown["column"] == "region"
    assert breakdown["slices"][0] == {"label": "South", "count": 2, "total": 700}


def test_unknown_filter_columns_are_ignored(dataset):
    parsed = filters(dataset, date_column="revenue", category_column="note")
    assert parsed.date_column is None
    assert parsed.category_column is None


def test_distinct_values_feed_the_category_dropdown(dataset):
    assert query.distinct_values(dataset, "region") == ["East", "North", "South"]
