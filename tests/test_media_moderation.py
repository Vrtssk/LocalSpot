import re
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.urls import reverse
from PIL import Image

from apps.listings.models import Listing, ListingImage
from apps.moderation.models import Report
from tests.factories import CategoryFactory, ListingFactory, UserFactory


def _make_image_bytes(
    fmt: str = "JPEG",
    size: tuple[int, int] = (2400, 1800),
    with_exif: bool = False,
) -> bytes:
    img = Image.new("RGB", size, color=(120, 180, 210))
    buf = BytesIO()
    if with_exif and fmt == "JPEG":
        exif = Image.Exif()
        # 0x010F = Make, 0x8825 = GPSInfo tag marker simulation via standard ImageDescription 0x010E
        exif[0x010F] = "CameraPhone"
        exif[0x010E] = "GPS:55.75,37.61"
        img.save(buf, format=fmt, exif=exif.tobytes())
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.mark.django_db
def test_upload_resizes_to_1600_strips_exif_and_uses_uuid_path(
    authenticated_client,
):
    category = CategoryFactory(slug="photo-cat")
    raw_bytes = _make_image_bytes(fmt="JPEG", size=(2400, 1800), with_exif=True)
    # убеждаемся, что в исходном файле реально есть EXIF
    with Image.open(BytesIO(raw_bytes)) as src:
        assert len(src.getexif()) > 0

    uploaded = SimpleUploadedFile("../../evil photo.jpg", raw_bytes, content_type="image/jpeg")
    payload = {
        "title": "Фотоаппарат зеркальный",
        "category": category.pk,
        "deal_type": Listing.DealType.SELL,
        "price": "15000.00",
        "description": "Отличный зеркальный фотоаппарат с объективом.",
        "address_text": "Москва, центр",
        "latitude": "55.7558",
        "longitude": "37.6173",
        "images": [uploaded],
    }

    resp = authenticated_client.post(reverse("listings:create"), payload)
    assert resp.status_code == 302

    listing = Listing.objects.get(title="Фотоаппарат зеркальный")
    assert listing.status == Listing.Status.PENDING_MODERATION

    photo = ListingImage.objects.get(listing=listing)
    assert re.fullmatch(rf"listings/{listing.pk}/[0-9a-f]{{32}}\.jpg", photo.image.name)

    with Image.open(photo.image.path) as saved:
        assert saved.format == "JPEG"
        assert max(saved.size) == 1600
        assert len(saved.getexif()) == 0


@pytest.mark.django_db
def test_upload_rejects_fake_image_oversized_and_sixth_photo(
    authenticated_client,
    authenticated_user,
):
    category = CategoryFactory(slug="val-cat")
    base_payload = {
        "title": "Тест плохого файла",
        "category": category.pk,
        "deal_type": Listing.DealType.SELL,
        "price": "1000.00",
        "description": "Описание объявления для проверки валидации фото.",
        "address_text": "Москва",
        "latitude": "55.75",
        "longitude": "37.61",
    }

    # 1. текстовый файл под видом .jpg
    fake_jpg = SimpleUploadedFile("virus.jpg", b"not an image at all", content_type="image/jpeg")
    r_fake = authenticated_client.post(
        reverse("listings:create"),
        {**base_payload, "images": [fake_jpg]},
    )
    assert r_fake.status_code == 200
    assert r_fake.context["form"].non_field_errors()
    assert not Listing.objects.filter(title="Тест плохого файла").exists()

    # 2. файл больше 5 МБ
    huge = SimpleUploadedFile(
        "huge.jpg",
        b"x" * (5 * 1024 * 1024 + 10),
        content_type="image/jpeg",
    )
    r_huge = authenticated_client.post(
        reverse("listings:create"),
        {**base_payload, "images": [huge]},
    )
    assert r_huge.status_code == 200
    assert r_huge.context["form"].non_field_errors()

    # 3. больше 5 фотографий
    valid_bytes = _make_image_bytes(fmt="PNG", size=(200, 200))
    six_files = [
        SimpleUploadedFile(f"p{i}.png", valid_bytes, content_type="image/png") for i in range(6)
    ]
    r_six = authenticated_client.post(
        reverse("listings:create"),
        {**base_payload, "images": six_files},
    )
    assert r_six.status_code == 200
    assert r_six.context["form"].non_field_errors()
    assert not Listing.objects.filter(author=authenticated_user).exists()


@pytest.mark.django_db
def test_moderation_rbac_blocks_guest_and_regular_user(client, authenticated_client):
    listing = ListingFactory(status=Listing.Status.PENDING_MODERATION)
    report = Report.objects.create(
        listing=ListingFactory(status=Listing.Status.PUBLISHED),
        reporter=UserFactory(),
        reason=Report.Reason.SPAM,
    )

    protected_gets = [
        reverse("moderation:queue"),
        reverse("moderation:reports"),
    ]
    protected_posts = [
        reverse("moderation:listing_decision", args=[listing.pk]),
        reverse("moderation:report_resolve", args=[report.pk]),
    ]

    for url in protected_gets:
        assert client.get(url).status_code == 403
        assert authenticated_client.get(url).status_code == 403

    for url in protected_posts:
        assert client.post(url, {"decision": "approve"}).status_code == 403
        assert authenticated_client.post(url, {"decision": "approve"}).status_code == 403


@pytest.mark.django_db
def test_moderation_approve_and_reject_flow(client, moderator_client):
    to_approve = ListingFactory(status=Listing.Status.PENDING_MODERATION, title="Одобряемый стол")
    to_reject = ListingFactory(status=Listing.Status.PENDING_MODERATION, title="Сомнительный лот")

    # пока в pending_moderation — в публичном каталоге их нет
    cat_before = client.get(reverse("listings:catalog")).content.decode()
    assert "Одобряемый стол" not in cat_before
    assert "Сомнительный лот" not in cat_before

    # модератор одобряет первое объявление
    r_app = moderator_client.post(
        reverse("moderation:listing_decision", args=[to_approve.pk]),
        {"decision": "approve"},
    )
    assert r_app.status_code == 302
    to_approve.refresh_from_db()
    assert to_approve.status == Listing.Status.PUBLISHED
    assert to_approve.reviewed_by is not None
    assert to_approve.reviewed_at is not None

    cat_after = client.get(reverse("listings:catalog")).content.decode()
    assert "Одобряемый стол" in cat_after

    # отклонение без причины не проходит
    r_empty = moderator_client.post(
        reverse("moderation:listing_decision", args=[to_reject.pk]),
        {"decision": "reject", "rejection_reason": "   "},
    )
    assert r_empty.status_code == 302
    to_reject.refresh_from_db()
    assert to_reject.status == Listing.Status.PENDING_MODERATION

    # отклонение с причиной переводит в rejected и видно автору в профиле
    r_rej = moderator_client.post(
        reverse("moderation:listing_decision", args=[to_reject.pk]),
        {"decision": "reject", "rejection_reason": "Запрещённая категория товара"},
    )
    assert r_rej.status_code == 302
    to_reject.refresh_from_db()
    assert to_reject.status == Listing.Status.REJECTED
    assert to_reject.rejection_reason == "Запрещённая категория товара"
    assert to_reject.reviewed_by is not None

    client.force_login(to_reject.author)
    prof_html = client.get(reverse("accounts:profile")).content.decode()
    assert "Запрещённая категория товара" in prof_html


@pytest.mark.django_db
def test_report_creation_uniqueness_and_moderator_resolution(client, moderator_client):
    listing = ListingFactory(status=Listing.Status.PUBLISHED)
    reporter = UserFactory()

    # уникальность на уровне БД (uniq_report_per_user_listing)
    first = Report.objects.create(
        listing=listing,
        reporter=reporter,
        reason=Report.Reason.FRAUD,
        comment="Подозрительная предоплата",
    )
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Report.objects.create(
                listing=listing,
                reporter=reporter,
                reason=Report.Reason.SPAM,
            )
    first.delete()

    # автор не может жаловаться на своё объявление
    client.force_login(listing.author)
    client.post(
        reverse("moderation:report_create", args=[listing.pk]),
        {"reason": Report.Reason.SPAM, "comment": "Сам на себя"},
    )
    assert Report.objects.filter(listing=listing).count() == 0

    # обычный пользователь подаёт жалобу
    client.force_login(reporter)
    form_page = client.get(reverse("moderation:report_create", args=[listing.pk]))
    assert '<select name="reason"' in form_page.content.decode()
    assert 'value="fraud"' in form_page.content.decode()
    assert '<textarea name="comment"' in form_page.content.decode()
    r_rep = client.post(
        reverse("moderation:report_create", args=[listing.pk]),
        {"reason": Report.Reason.FRAUD, "comment": "Просит перевод на чужую карту"},
    )
    assert r_rep.status_code == 302
    report = Report.objects.get(listing=listing, reporter=reporter)
    assert report.status == Report.Status.OPEN

    # повторная жалоба через форму отклоняется без 500
    r_dup = client.post(
        reverse("moderation:report_create", args=[listing.pk]),
        {"reason": Report.Reason.SPAM, "comment": "Дубль"},
    )
    assert r_dup.status_code == 302
    assert Report.objects.filter(listing=listing, reporter=reporter).count() == 1

    # модератор закрывает жалобу со скрытием объявления
    r_res = moderator_client.post(
        reverse("moderation:report_resolve", args=[report.pk]),
        {"decision": "resolved", "hide_listing": "1"},
    )
    assert r_res.status_code == 302
    report.refresh_from_db()
    listing.refresh_from_db()
    assert report.status == Report.Status.RESOLVED
    assert report.resolved_by is not None
    assert report.resolved_at is not None
    assert listing.status == Listing.Status.ARCHIVED


@pytest.mark.django_db
def test_edit_adds_five_images_and_requeues_listing(authenticated_client, authenticated_user):
    listing = ListingFactory(author=authenticated_user, reviewed_by=UserFactory(role="moderator"))
    url = reverse("listings:edit", args=[listing.pk])
    data = {
        "title": listing.title,
        "category": listing.category_id,
        "deal_type": listing.deal_type,
        "price": listing.price,
        "description": listing.description,
        "address_text": listing.address_text,
        "latitude": listing.latitude,
        "longitude": listing.longitude,
    }
    files = [
        SimpleUploadedFile("photo.jpg", _make_image_bytes(fmt, (42, 24)))
        for fmt in ("PNG", "WEBP", "JPEG", "PNG", "JPEG")
    ]
    assert authenticated_client.post(url, {**data, "images": files}).status_code == 302
    listing.refresh_from_db()
    assert listing.status == Listing.Status.PENDING_MODERATION
    assert listing.reviewed_by is None
    assert list(listing.images.values_list("sort_order", flat=True)) == list(range(5))
    for photo in listing.images.all():
        with Image.open(photo.image.path) as saved:
            assert saved.format == "JPEG"
            assert saved.size == (42, 24)

    extra = SimpleUploadedFile("six.jpg", _make_image_bytes(size=(10, 10)))
    response = authenticated_client.post(url, {**data, "title": "Изменено", "images": extra})
    assert "не более 5" in response.content.decode()
    listing.refresh_from_db()
    assert listing.title == data["title"]
    assert listing.images.count() == 5


@pytest.mark.django_db
def test_queue_rejects_stale_and_repeated_decisions(moderator_client):
    listing = ListingFactory(status=Listing.Status.PENDING_MODERATION)
    url = reverse("moderation:listing_decision", args=[listing.pk])
    version = listing.updated_at.isoformat()
    assert version in moderator_client.get(reverse("moderation:queue")).content.decode()
    assert moderator_client.get(url).status_code == 405
    listing.title = "Новая версия"
    listing.save()
    moderator_client.post(url, {"decision": "approve", "version": version})
    listing.refresh_from_db()
    assert listing.status == Listing.Status.PENDING_MODERATION
    moderator_client.post(url, {"decision": "approve", "version": listing.updated_at.isoformat()})
    moderator_client.post(url, {"decision": "reject", "rejection_reason": "Повтор"})
    listing.refresh_from_db()
    assert listing.status == Listing.Status.PUBLISHED


@pytest.mark.django_db
@pytest.mark.parametrize("decision", ["dismissed", "resolved"])
def test_close_report_without_hiding(moderator_client, decision):
    report = Report.objects.create(
        listing=ListingFactory(), reporter=UserFactory(), reason=Report.Reason.SPAM
    )
    url = reverse("moderation:report_resolve", args=[report.pk])
    assert moderator_client.get(url).status_code == 405
    assert url in moderator_client.get(reverse("moderation:reports")).content.decode()
    moderator_client.post(url, {"decision": decision})
    moderator_client.post(url, {"decision": "resolved", "hide_listing": "1"})
    report.refresh_from_db()
    assert report.status == decision
    assert report.resolved_by.username == "test_mod"
    assert report.resolved_at is not None
    assert report.listing.status == Listing.Status.PUBLISHED
    assert url not in moderator_client.get(reverse("moderation:reports")).content.decode()
