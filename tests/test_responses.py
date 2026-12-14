from decimal import Decimal

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.urls import reverse

from apps.listings.forms import ListingResponseForm
from apps.listings.models import ListingResponse
from tests.factories import ListingFactory, ListingResponseFactory, UserFactory


@pytest.mark.django_db
def test_duplicate_response_violates_unique_constraint():
    first = ListingResponseFactory()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ListingResponse.objects.create(
                listing=first.listing,
                buyer=first.buyer,
                contact_info="@dup_buyer",
                message="Повторный отклик на то же объявление",
            )


@pytest.mark.django_db
def test_negative_offered_price_violates_check_constraint():
    listing = ListingFactory()
    buyer = UserFactory()
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ListingResponse.objects.create(
                listing=listing,
                buyer=buyer,
                offered_price=Decimal("-50.00"),
                contact_info="@buyer",
                message="Предлагаю отрицательную цену",
            )


@pytest.mark.django_db
def test_listing_response_form_validation():
    valid_form = ListingResponseForm(
        data={
            "offered_price": "950.00",
            "contact_info": "+7 999 123-45-67",
            "message": "Готов забрать сегодня вечером.",
        }
    )
    assert valid_form.is_valid() is True

    invalid_form = ListingResponseForm(
        data={
            "offered_price": "-10",
            "contact_info": "   ",
            "message": "   ",
        }
    )
    assert invalid_form.is_valid() is False
    assert "offered_price" in invalid_form.errors
    assert "contact_info" in invalid_form.errors
    assert "message" in invalid_form.errors


@pytest.mark.django_db
def test_buyer_response_and_seller_status_update_send_emails(client):
    listing = ListingFactory()
    buyer = UserFactory(email="buyer_notify@example.com")

    # автор не может откликнуться на собственное объявление
    client.force_login(listing.author)
    self_res = client.post(
        reverse("listings:respond", args=[listing.pk]),
        {"contact_info": "@seller", "message": "Сам себе"},
    )
    assert self_res.status_code == 302
    assert ListingResponse.objects.filter(listing=listing, buyer=listing.author).count() == 0

    # покупатель отправляет отклик -> письмо продавцу
    client.force_login(buyer)
    res = client.post(
        reverse("listings:respond", args=[listing.pk]),
        {
            "offered_price": "1100.00",
            "contact_info": "@buyer_notify",
            "message": "Заберу завтра утром",
        },
    )
    assert res.status_code == 302
    resp_obj = ListingResponse.objects.get(listing=listing, buyer=buyer)
    assert len(mail.outbox) == 1
    assert listing.author.email in mail.outbox[0].to

    # покупатель не может менять статус своего отклика -> 403
    forbidden = client.post(
        reverse("listings:response_status", args=[resp_obj.pk]),
        {"status": ListingResponse.Status.ACCEPTED},
    )
    assert forbidden.status_code == 403

    # продавец принимает отклик -> письмо покупателю
    mail.outbox.clear()
    client.force_login(listing.author)
    ok = client.post(
        reverse("listings:response_status", args=[resp_obj.pk]),
        {"status": ListingResponse.Status.ACCEPTED},
    )
    assert ok.status_code == 302
    resp_obj.refresh_from_db()
    assert resp_obj.status == ListingResponse.Status.ACCEPTED
    assert len(mail.outbox) == 1
    assert buyer.email in mail.outbox[0].to
