from django.contrib import admin

from apps.listings.models import Category, Listing, ListingImage, ListingResponse


class ListingImageInline(admin.TabularInline):
    model = ListingImage
    extra = 0
    readonly_fields = ("image", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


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
    inlines = [ListingImageInline]


@admin.register(ListingImage)
class ListingImageAdmin(admin.ModelAdmin):
    readonly_fields = ("listing", "image")
    list_display = ("id", "listing", "sort_order", "created_at")
    list_filter = ("created_at",)
    search_fields = ("listing__title",)

    def has_add_permission(self, request):
        return False


@admin.register(ListingResponse)
class ListingResponseAdmin(admin.ModelAdmin):
    list_display = ("id", "listing", "buyer", "offered_price", "status", "created_at")
    list_filter = ("status", "created_at")
    search_fields = ("listing__title", "buyer__username", "contact_info", "message")
