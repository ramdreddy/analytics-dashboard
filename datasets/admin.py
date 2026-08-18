from django.contrib import admin

from .models import Dataset, DatasetRow


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ("name", "owner", "status", "row_count", "uploaded_at")
    list_filter = ("status",)
    search_fields = ("name", "original_filename")


@admin.register(DatasetRow)
class DatasetRowAdmin(admin.ModelAdmin):
    list_display = ("id", "dataset")
    list_select_related = ("dataset",)
