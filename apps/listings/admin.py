from django.contrib import admin

from apps.listings.models import Category, Listing, ListingResponse


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "slug", "icon")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("id", "title", "category", "deal_type", "price", "status", "created_at")
    list_filter = ("status", "deal_type", "category")
    search_fields = ("title", "description", "address_text")


@admin.register(ListingResponse)
class ListingResponseAdmin(admin.ModelAdmin):
    list_display = ("id", "listing", "buyer", "offered_price", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("listing__title", "buyer__username", "contact_info", "message")
