from django.urls import path

from apps.listings import views

app_name = "listings"

urlpatterns = [
    path("", views.catalog_view, name="catalog"),
    path("listings/new/", views.listing_create_view, name="create"),
    path("listings/<int:pk>/", views.listing_detail_view, name="detail"),
    path("listings/<int:pk>/edit/", views.listing_edit_view, name="edit"),
    path("listings/<int:pk>/delete/", views.listing_delete_view, name="delete"),
]
