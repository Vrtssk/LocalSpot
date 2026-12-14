from decimal import Decimal

import pytest
from django.core.management import call_command
from django.urls import reverse

from apps.listings.forms import ListingForm
from apps.listings.models import Category, Listing
from tests.factories import CategoryFactory, ListingFactory


@pytest.mark.django_db
def test_seed_data_is_idempotent():
    call_command("seed_data")
    first_count = Category.objects.count()
    assert first_count == 6

    call_command("seed_data")
    assert Category.objects.count() == first_count


@pytest.mark.django_db
def test_anonymous_redirected_from_listing_mutations(client):
    listing = ListingFactory()

    assert client.get(reverse("listings:create")).status_code == 302
    assert client.get(reverse("listings:edit", args=[listing.pk])).status_code == 302
    assert client.post(reverse("listings:delete", args=[listing.pk])).status_code == 302


@pytest.mark.django_db
def test_authenticated_user_can_create_listing(authenticated_client, authenticated_user):
    category = CategoryFactory(slug="electronics")
    payload = {
        "title": "Смартфон в отличном состоянии",
        "category": category.pk,
        "deal_type": Listing.DealType.SELL,
        "price": "25000.00",
        "description": "Полный комплект, экран без царапин, батарея держит день.",
        "address_text": "Москва, ул. Арбат, 10",
        "latitude": "55.752220",
        "longitude": "37.615560",
    }

    response = authenticated_client.post(reverse("listings:create"), payload)
    assert response.status_code == 302

    created = Listing.objects.get(title="Смартфон в отличном состоянии")
    assert created.author == authenticated_user
    assert created.category == category
    assert created.status in {Listing.Status.PUBLISHED, Listing.Status.PENDING_MODERATION}


@pytest.mark.django_db
def test_author_can_edit_and_post_delete_listing(authenticated_client, authenticated_user):
    listing = ListingFactory(author=authenticated_user, title="Старый велосипед")
    payload = {
        "title": "Обновлённый велосипед",
        "category": listing.category.pk,
        "deal_type": Listing.DealType.SELL,
        "price": "8500.00",
        "description": "Смазана цепь, новые покрышки, готов к сезону.",
        "address_text": listing.address_text,
        "latitude": str(listing.latitude),
        "longitude": str(listing.longitude),
    }

    edit_res = authenticated_client.post(reverse("listings:edit", args=[listing.pk]), payload)
    assert edit_res.status_code == 302
    listing.refresh_from_db()
    assert listing.title == "Обновлённый велосипед"
    assert listing.price == Decimal("8500.00")

    del_res = authenticated_client.post(reverse("listings:delete", args=[listing.pk]))
    assert del_res.status_code == 302
    listing.refresh_from_db()
    assert listing.status == Listing.Status.ARCHIVED


@pytest.mark.django_db
def test_stranger_cannot_edit_or_post_delete_listing(authenticated_client):
    other_listing = ListingFactory(title="Исходный заголовок")

    edit_res = authenticated_client.post(
        reverse("listings:edit", args=[other_listing.pk]),
        {"title": "Попытка взлома"},
    )
    del_res = authenticated_client.post(reverse("listings:delete", args=[other_listing.pk]))

    assert edit_res.status_code == 403
    assert del_res.status_code == 403
    other_listing.refresh_from_db()
    assert other_listing.title == "Исходный заголовок"
    assert other_listing.status == Listing.Status.PUBLISHED


@pytest.mark.django_db
@pytest.mark.parametrize(
    "hidden_status",
    [Listing.Status.DRAFT, Listing.Status.PENDING_MODERATION, Listing.Status.REJECTED],
)
def test_unpublished_listing_hidden_from_guest_and_stranger_but_visible_to_author(
    client, authenticated_client, hidden_status
):
    listing = ListingFactory(status=hidden_status)
    url = reverse("listings:detail", args=[listing.pk])

    assert client.get(url).status_code == 404
    assert authenticated_client.get(url).status_code == 404

    client.force_login(listing.author)
    assert client.get(url).status_code == 200


@pytest.mark.django_db
def test_listing_form_validation_rejects_invalid_data():
    category = CategoryFactory()

    bad_price_form = ListingForm(
        data={
            "title": "Нормальный заголовок",
            "category": category.pk,
            "deal_type": Listing.DealType.SELL,
            "price": "-100",
            "description": "Достаточно длинное описание товара.",
            "address_text": "Москва, центр",
            "latitude": "95.0",
            "longitude": "190.0",
        }
    )
    assert bad_price_form.is_valid() is False
    assert "price" in bad_price_form.errors
    assert "latitude" in bad_price_form.errors
    assert "longitude" in bad_price_form.errors

    free_with_price = ListingForm(
        data={
            "title": "Отдам книги",
            "category": category.pk,
            "deal_type": Listing.DealType.FREE,
            "price": "500",
            "description": "Коробка художественных книг в хорошем состоянии.",
            "address_text": "Москва, центр",
            "latitude": "55.75",
            "longitude": "37.61",
        }
    )
    assert free_with_price.is_valid() is False
    assert "price" in free_with_price.errors


@pytest.mark.django_db
def test_catalog_pagination_12_per_page_and_search(client):
    cat = CategoryFactory(slug="electronics")
    ListingFactory.create_batch(13, category=cat, title="Ноутбук Pro", status="published")
    ListingFactory(title="Диван угловой", status="published")

    page1 = client.get(reverse("listings:catalog"), {"q": "Ноутбук", "category": "electronics"})
    page2 = client.get(
        reverse("listings:catalog"),
        {"q": "Ноутбук", "category": "electronics", "page": 2},
    )

    assert page1.status_code == 200
    assert page2.status_code == 200
    assert len(page1.context["page_obj"]) == 12
    assert len(page2.context["page_obj"]) == 1
    titles_p1 = [item.title for item in page1.context["page_obj"]]
    assert "Диван угловой" not in titles_p1


@pytest.mark.django_db
def test_catalog_filters_by_category_deal_type_price_and_sort(client):
    cat_a = CategoryFactory(slug="furniture")
    cat_b = CategoryFactory(slug="services")

    cheap = ListingFactory(
        category=cat_a,
        deal_type=Listing.DealType.SELL,
        price=Decimal("1000.00"),
    )
    expensive = ListingFactory(
        category=cat_a,
        deal_type=Listing.DealType.SELL,
        price=Decimal("5000.00"),
    )
    ListingFactory(
        category=cat_a,
        deal_type=Listing.DealType.SELL,
        price=Decimal("20000.00"),
    )
    ListingFactory(
        category=cat_b,
        deal_type=Listing.DealType.SERVICE,
        price=Decimal("2000.00"),
    )

    res_asc = client.get(
        reverse("listings:catalog"),
        {
            "category": "furniture",
            "deal_type": "sell",
            "min_price": "500",
            "max_price": "10000",
            "sort": "price_asc",
        },
    )
    assert res_asc.status_code == 200
    assert [item.pk for item in res_asc.context["page_obj"]] == [cheap.pk, expensive.pk]

    res_desc = client.get(
        reverse("listings:catalog"),
        {
            "category": "furniture",
            "deal_type": "sell",
            "min_price": "500",
            "max_price": "10000",
            "sort": "price_desc",
        },
    )
    assert res_desc.status_code == 200
    assert [item.pk for item in res_desc.context["page_obj"]] == [expensive.pk, cheap.pk]


@pytest.mark.django_db
def test_catalog_filter_state_flags(client):
    home = client.get(reverse("listings:catalog"))
    assert home.status_code == 200
    assert home.context["has_active_filters"] is False
    assert home.context["show_catalog_filters"] is False

    paginated = client.get(reverse("listings:catalog"), {"page": 2})
    assert paginated.context["has_active_filters"] is False
    assert paginated.context["show_catalog_filters"] is False

    empty_search = client.get(reverse("listings:catalog"), {"q": ""})
    assert empty_search.context["has_active_filters"] is False
    assert empty_search.context["show_catalog_filters"] is True

    with_query = client.get(reverse("listings:catalog"), {"q": "велосипед"})
    assert with_query.context["has_active_filters"] is True
    assert with_query.context["show_catalog_filters"] is True

    with_category = client.get(reverse("listings:catalog"), {"category": "electronics"})
    assert with_category.context["has_active_filters"] is True
    assert with_category.context["show_catalog_filters"] is True

    with_price = client.get(reverse("listings:catalog"), {"min_price": "500"})
    assert with_price.context["has_active_filters"] is True
    assert with_price.context["show_catalog_filters"] is True


@pytest.mark.django_db
def test_map_markers_filters_by_bbox_and_published(client):
    inside = ListingFactory(
        latitude=55.75,
        longitude=37.61,
        deal_type=Listing.DealType.SELL,
        status=Listing.Status.PUBLISHED,
    )
    ListingFactory(latitude=59.93, longitude=30.33, status=Listing.Status.PUBLISHED)
    ListingFactory(latitude=55.76, longitude=37.62, status=Listing.Status.PENDING_MODERATION)

    res = client.get(reverse("listings:map_markers"), {"bbox": "37.0,55.0,38.0,56.0"})
    assert res.status_code == 200
    markers = res.json()["markers"]
    assert [m["id"] for m in markers] == [inside.pk]
    assert markers[0]["deal_type"] == "sell"
    assert set(markers[0].keys()) == {
        "id",
        "title",
        "price",
        "deal_type",
        "lat",
        "lng",
        "url",
        "category",
    }
