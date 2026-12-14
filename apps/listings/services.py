from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import F, Q, QuerySet
from django.urls import reverse

from apps.accounts.decorators import is_moderator
from apps.listings.models import Category, Listing, ListingResponse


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


def get_map_markers(params) -> list[dict]:
    qs = filter_listings_queryset(params)
    return [
        {
            "id": item.pk,
            "title": item.title,
            "price": str(item.price) if item.price is not None else None,
            "deal_type": item.deal_type,
            "lat": item.latitude,
            "lng": item.longitude,
            "url": reverse("listings:detail", args=[item.pk]),
            "category": item.category.name,
        }
        for item in qs[:200]
    ]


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
    if listing.status == Listing.Status.ARCHIVED:
        raise PermissionDenied("Нельзя редактировать архивное объявление.")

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


def _sanitize_header_text(value: str) -> str:
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def send_new_response_notification(response: ListingResponse) -> None:
    listing = response.listing
    seller = listing.author
    safe_title = _sanitize_header_text(listing.title)
    offered_price_line = (
        f"Предложенная цена: {response.offered_price}\n"
        if response.offered_price is not None
        else ""
    )
    subject = f"Новый отклик на объявление «{safe_title}»"
    message = (
        f"Здравствуйте, {seller.username}!\n\n"
        f"Пользователь {response.buyer.username} откликнулся на ваше объявление "
        f"«{safe_title}».\n"
        f"{offered_price_line}"
        f"Контакты покупателя: {response.contact_info}\n"
        f"Сообщение: {response.message}\n"
    )
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[seller.email],
        fail_silently=False,
    )


def create_listing_response(listing: Listing, buyer, data: dict) -> ListingResponse:
    if listing.status != Listing.Status.PUBLISHED:
        raise ValidationError("Откликнуться можно только на опубликованное объявление.")
    if listing.author_id == buyer.pk:
        raise ValidationError("Нельзя откликнуться на собственное объявление.")
    if ListingResponse.objects.filter(listing=listing, buyer=buyer).exists():
        raise ValidationError("Вы уже откликались на это объявление.")

    try:
        with transaction.atomic():
            response = ListingResponse.objects.create(
                listing=listing,
                buyer=buyer,
                status=ListingResponse.Status.PENDING,
                **data,
            )
    except IntegrityError as exc:
        raise ValidationError("Вы уже откликались на это объявление.") from exc

    send_new_response_notification(response)
    return response


def send_response_status_notification(response_obj: ListingResponse) -> None:
    listing = response_obj.listing
    buyer = response_obj.buyer
    safe_title = _sanitize_header_text(listing.title)
    status_label = response_obj.get_status_display()
    subject = f"Статус вашего отклика на «{safe_title}» обновлён"
    message = (
        f"Здравствуйте, {buyer.username}!\n\n"
        f"Продавец обновил статус вашего отклика на объявление «{safe_title}».\n"
        f"Новый статус: {status_label}.\n"
    )
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[buyer.email],
        fail_silently=False,
    )


def update_response_status(
    response_obj: ListingResponse,
    seller,
    new_status: str,
) -> ListingResponse:
    if response_obj.listing.author_id != seller.pk:
        raise PermissionDenied("Только автор объявления может менять статус отклика.")
    if new_status not in {ListingResponse.Status.ACCEPTED, ListingResponse.Status.REJECTED}:
        raise ValidationError("Недопустимый статус отклика.")

    with transaction.atomic():
        updated = ListingResponse.objects.filter(
            pk=response_obj.pk,
            status=ListingResponse.Status.PENDING,
        ).update(status=new_status)
        if updated == 0:
            raise ValidationError("Статус этого отклика уже был изменён.")
        response_obj.status = new_status

    send_response_status_notification(response_obj)
    return response_obj
