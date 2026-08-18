from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import query
from .forms import UploadForm
from .ingest import NUMERIC
from .models import Dataset
from .services import create_dataset

PREVIEW_ROWS = 25


def _owned(request, pk):
    return get_object_or_404(Dataset, pk=pk, owner=request.user)


@login_required
def dataset_list(request):
    form = UploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        dataset = create_dataset(
            request.user, form.cleaned_data["file"], form.cleaned_data["name"]
        )
        messages.success(request, f"“{dataset.name}” is being processed.")
        return redirect("dataset-detail", pk=dataset.pk)

    return render(
        request,
        "datasets/dataset_list.html",
        {"datasets": Dataset.objects.filter(owner=request.user), "form": form},
    )


@login_required
def dataset_detail(request, pk):
    dataset = _owned(request, pk)
    context = {"dataset": dataset}
    if dataset.is_ready:
        context |= _dashboard_context(dataset, request.GET)
    return render(request, "datasets/dataset_detail.html", context)


@login_required
def dataset_status(request, pk):
    """Polled by HTMX until ingestion finishes."""
    dataset = _owned(request, pk)
    if dataset.is_ready:
        context = {"dataset": dataset} | _dashboard_context(dataset, request.GET)
        return render(request, "datasets/partials/dashboard.html", context)
    return render(request, "datasets/partials/status.html", {"dataset": dataset})


@login_required
def dashboard_panel(request, pk):
    """Re-rendered whenever the filter form changes."""
    dataset = _owned(request, pk)
    context = {"dataset": dataset} | _dashboard_context(dataset, request.GET)
    return render(request, "datasets/partials/dashboard.html", context)


@login_required
@require_POST
def dataset_delete(request, pk):
    dataset = _owned(request, pk)
    dataset.file.delete(save=False)
    dataset.delete()
    messages.success(request, f"Deleted “{dataset.name}”.")
    return redirect("dataset-list")


def _dashboard_context(dataset, params):
    filters = query.RowFilters.from_params(dataset, params)
    numeric_columns = dataset.columns_of_type(NUMERIC)

    value_column = params.get("value_column") or ""
    if value_column not in numeric_columns:
        value_column = numeric_columns[0] if numeric_columns else ""

    granularity = params.get("granularity")
    if granularity not in query.GRANULARITY_WIDTHS:
        granularity = "day"

    column_names = [c["name"] for c in dataset.column_schema]
    preview = query.rows_for(dataset, filters).order_by("id")[:PREVIEW_ROWS]

    return {
        "filters": filters,
        "summary": query.summarize(dataset, filters),
        "numeric_columns": numeric_columns,
        "value_column": value_column,
        "granularity": granularity,
        "categories": query.distinct_values(dataset, filters.category_column),
        "column_names": column_names,
        "preview_rows": [
            [row.data.get(name) for name in column_names] for row in preview
        ],
        "chart_data": {
            "time_series": query.time_series(
                dataset, filters, value_column, granularity
            ),
            "breakdown": query.category_breakdown(
                dataset, filters, value_column=value_column
            ),
        },
    }
