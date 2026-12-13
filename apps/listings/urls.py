from django.urls import path

from apps.listings import views

app_name = "listings"

urlpatterns = [
    path("", views.catalog_view, name="catalog"),
    path("map/markers/", views.map_markers_view, name="map_markers"),
    path("listings/new/", views.listing_create_view, name="create"),
    path("listings/<int:pk>/", views.listing_detail_view, name="detail"),
    path("listings/<int:pk>/edit/", views.listing_edit_view, name="edit"),
    path("listings/<int:pk>/delete/", views.listing_delete_view, name="delete"),
    path("listings/<int:pk>/responses/", views.respond_view, name="respond"),
    path("responses/<int:pk>/status/", views.response_status_view, name="response_status"),
]
