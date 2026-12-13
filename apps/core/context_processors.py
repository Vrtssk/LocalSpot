def global_categories(request) -> dict:
    from apps.listings.models import Category

    return {"nav_categories": Category.objects.order_by("name")}
