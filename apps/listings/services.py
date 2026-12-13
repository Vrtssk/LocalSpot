from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q, QuerySet

from apps.accounts.decorators import is_moderator
from apps.listings.models import Category, Listing


def _parse_decimal(raw_value) -> Decimal | None:
    if raw_value in (None, ""):
        return None
    if isinstance(raw_value, Decimal):
        return raw_value
    try:
        return Decimal(str(raw_value).strip())
    except InvalidOperation:
        return None


def _parse_bbox(raw_bbox: str) -> tuple[float, float, float, float] | None:
    parts = [part.strip() for part in raw_bbox.split(",")]
    if len(parts) != 4:
        return None
    try:
        min_lng, min_lat, max_lng, max_lat = (float(part) for part in parts)
    except ValueError:
        return None
    if not (-180.0 <= min_lng <= max_lng <= 180.0 and -90.0 <= min_lat <= max_lat <= 90.0):
        return None
    return min_lng, min_lat, max_lng, max_lat


def filter_listings_queryset(params) -> QuerySet[Listing]:
    qs = Listing.objects.filter(status=Listing.Status.PUBLISHED).select_related(
        "author",
        "category",
    )
    if not params:
        return qs.order_by("-created_at")

    q = str(params.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q) | Q(description__icontains=q) | Q(address_text__icontains=q)
        )

    category = params.get("category")
    if isinstance(category, Category):
        qs = qs.filter(category=category)
    elif isinstance(category, str) and category.strip():
        qs = qs.filter(category__slug=category.strip())

    deal_type = str(params.get("deal_type") or "").strip()
    if deal_type in Listing.DealType.values:
        qs = qs.filter(deal_type=deal_type)

    min_price = _parse_decimal(params.get("min_price"))
    if min_price is not None and min_price >= 0:
        qs = qs.filter(price__gte=min_price)

    max_price = _parse_decimal(params.get("max_price"))
    if max_price is not None and max_price >= 0:
        qs = qs.filter(price__lte=max_price)

    raw_bbox = str(params.get("bbox") or "").strip()
    if raw_bbox:
        parsed_bbox = _parse_bbox(raw_bbox)
        if parsed_bbox is not None:
            min_lng, min_lat, max_lng, max_lat = parsed_bbox
            qs = qs.filter(
                latitude__gte=min_lat,
                latitude__lte=max_lat,
                longitude__gte=min_lng,
                longitude__lte=max_lng,
            )

    sort = str(params.get("sort") or "newest").strip()
    if sort == "price_asc":
        return qs.order_by(F("price").asc(nulls_last=True), "-created_at")
    if sort == "price_desc":
        return qs.order_by(F("price").desc(nulls_last=True), "-created_at")
    return qs.order_by("-created_at")


def create_listing(author, cleaned_data: dict, files=None) -> Listing:
    data = dict(cleaned_data)
    save_as_draft = bool(data.pop("save_as_draft", False))

    if save_as_draft:
        status = Listing.Status.DRAFT
    elif getattr(settings, "AUTO_PUBLISH_IN_DEV", False):
        status = Listing.Status.PUBLISHED
    else:
        status = Listing.Status.PENDING_MODERATION

    return Listing.objects.create(author=author, status=status, **data)


def update_listing(listing: Listing, actor, cleaned_data: dict, files=None) -> Listing:
    if listing.author_id != actor.pk and not is_moderator(actor):
        raise PermissionDenied("Нельзя редактировать чужое объявление.")

    data = dict(cleaned_data)
    save_as_draft = data.pop("save_as_draft", None)

    for field, value in data.items():
        setattr(listing, field, value)

    if save_as_draft is True:
        listing.status = Listing.Status.DRAFT
    elif listing.status == Listing.Status.PUBLISHED and not getattr(
        settings, "AUTO_PUBLISH_IN_DEV", False
    ):
        listing.status = Listing.Status.PENDING_MODERATION
        listing.rejection_reason = ""
    elif listing.status in (Listing.Status.DRAFT, Listing.Status.REJECTED) and (
        save_as_draft is False
    ):
        listing.status = (
            Listing.Status.PUBLISHED
            if getattr(settings, "AUTO_PUBLISH_IN_DEV", False)
            else Listing.Status.PENDING_MODERATION
        )
        listing.rejection_reason = ""

    listing.save()
    return listing


def archive_or_delete_listing(listing: Listing, actor) -> Listing:
    if listing.author_id != actor.pk and not is_moderator(actor):
        raise PermissionDenied("Нельзя удалить чужое объявление.")

    listing.status = Listing.Status.ARCHIVED
    listing.save(update_fields=["status", "updated_at"])
    return listing
