import uuid
import warnings
from decimal import Decimal, InvalidOperation
from io import BytesIO

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import F, Max, Q, QuerySet
from django.urls import reverse
from PIL import Image, ImageOps

from apps.accounts.decorators import is_moderator
from apps.listings.models import Category, Listing, ListingImage, ListingResponse

MAX_IMAGES_PER_LISTING = 5
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = (1600, 1600)
ALLOWED_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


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


def _extract_uploaded_images(files) -> list:
    if not files:
        return []
    if hasattr(files, "getlist"):
        return list(files.getlist("images"))
    if isinstance(files, dict):
        raw = files.get("images")
        if raw is None:
            return []
        return list(raw) if isinstance(raw, (list, tuple)) else [raw]
    return list(files)


@transaction.atomic
def process_and_save_images(listing: Listing, files) -> list[ListingImage]:
    uploaded_files = _extract_uploaded_images(files)
    if not uploaded_files:
        return []

    # При параллельных загрузках проверяем лимит под блокировкой, без кэша prefetch.
    Listing.objects.select_for_update().get(pk=listing.pk)
    images = ListingImage.objects.filter(listing=listing)
    if images.count() + len(uploaded_files) > MAX_IMAGES_PER_LISTING:
        raise ValidationError(
            f"Можно прикрепить не более {MAX_IMAGES_PER_LISTING} фотографий к объявлению."
        )

    processed_payloads: list[bytes] = []
    for uploaded in uploaded_files:
        if uploaded.size > MAX_IMAGE_SIZE_BYTES:
            raise ValidationError("Размер каждой фотографии не должен превышать 5 МБ.")

        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                uploaded.seek(0)
                with Image.open(uploaded, formats=ALLOWED_IMAGE_FORMATS) as img:
                    img.verify()
                uploaded.seek(0)
                with Image.open(uploaded, formats=ALLOWED_IMAGE_FORMATS) as img:
                    rgb_img = ImageOps.exif_transpose(img).convert("RGB")
                    rgb_img.thumbnail(MAX_IMAGE_DIMENSION)
                    buf = BytesIO()
                    rgb_img.save(buf, format="JPEG", quality=85, optimize=True)
                    processed_payloads.append(buf.getvalue())
        except (
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            OSError,
            SyntaxError,
            ValueError,
            EOFError,
        ) as exc:
            raise ValidationError(
                "Файл повреждён или не является изображением (допустимы JPEG, PNG, WEBP)."
            ) from exc

    max_order = images.aggregate(max_order=Max("sort_order"))["max_order"]
    start_order = 0 if max_order is None else max_order + 1

    saved_images: list[ListingImage] = []
    for idx, payload in enumerate(processed_payloads):
        saved_images.append(
            ListingImage.objects.create(
                listing=listing,
                image=ContentFile(payload, name=f"{uuid.uuid4().hex}.jpg"),
                sort_order=start_order + idx,
            )
        )
    return saved_images


def filter_listings_queryset(params) -> QuerySet[Listing]:
    qs = (
        Listing.objects.filter(status=Listing.Status.PUBLISHED)
        .select_related("author", "category")
        .prefetch_related("images")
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

    with transaction.atomic():
        listing = Listing.objects.create(author=author, status=status, **data)
        process_and_save_images(listing, files)
    return listing


def update_listing(listing: Listing, actor, cleaned_data: dict, files=None) -> Listing:
    if listing.author_id != actor.pk and not is_moderator(actor):
        raise PermissionDenied("Нельзя редактировать чужое объявление.")
    if listing.status == Listing.Status.ARCHIVED:
        raise PermissionDenied("Нельзя редактировать архивное объявление.")

    data = dict(cleaned_data)
    save_as_draft = data.pop("save_as_draft", False)

    for field, value in data.items():
        setattr(listing, field, value)

    if save_as_draft:
        listing.status = Listing.Status.DRAFT
    else:
        listing.status = (
            Listing.Status.PUBLISHED
            if settings.AUTO_PUBLISH_IN_DEV
            else Listing.Status.PENDING_MODERATION
        )
    listing.rejection_reason = ""
    listing.reviewed_by = None
    listing.reviewed_at = None

    with transaction.atomic():
        listing.save()
        process_and_save_images(listing, files)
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
