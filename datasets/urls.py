from django.urls import path

from . import views

urlpatterns = [
    path("", views.dataset_list, name="dataset-list"),
    path("datasets/<int:pk>/", views.dataset_detail, name="dataset-detail"),
    path("datasets/<int:pk>/status/", views.dataset_status, name="dataset-status"),
    path("datasets/<int:pk>/panel/", views.dashboard_panel, name="dataset-panel"),
    path("datasets/<int:pk>/delete/", views.dataset_delete, name="dataset-delete"),
]
