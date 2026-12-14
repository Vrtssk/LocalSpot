import pytest
from django.core import mail
from django.core.cache import cache
from django.urls import reverse

from apps.accounts.models import PasswordResetToken
from apps.accounts.services import create_password_reset_token, verify_reset_token
from apps.listings.models import Listing, ListingResponse
from tests.factories import ListingFactory, ListingResponseFactory, UserFactory


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_catalog_sends_strict_origin_referrer_policy_for_osm(client):
    resp = client.get(reverse("listings:catalog"))
    assert resp.status_code == 200
    assert resp["Referrer-Policy"] == "strict-origin-when-cross-origin"


@pytest.mark.django_db
def test_reset_password_sets_no_referrer_and_no_store_headers(client):
    user = UserFactory(email="headers@example.com")
    raw_token = create_password_reset_token(user)
    resp = client.get(reverse("accounts:reset_password"), {"token": raw_token})
    assert resp.status_code == 200
    assert resp["Referrer-Policy"] == "no-referrer"
    assert resp["Cache-Control"] == "no-store"


@pytest.mark.django_db
def test_weak_password_rejected_on_register(client):
    resp = client.post(
        reverse("accounts:register"),
        {
            "username": "weakuser",
            "email": "weak@example.com",
            "city": "Минск",
            "password1": "123456",
            "password2": "123456",
        },
    )
    assert resp.status_code == 200
    assert "password2" in resp.context["form"].errors


@pytest.mark.django_db
def test_login_rate_limited_after_repeated_failures(client):
    user = UserFactory(username="bruteforce_target")
    url = reverse("accounts:login")
    for _ in range(10):
        resp = client.post(url, {"username": user.username, "password": "wrong"})
        assert resp.status_code == 200

    blocked = client.post(url, {"username": user.username, "password": "Test-pass-123!"})
    assert blocked.status_code == 429
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_new_reset_token_revokes_previous_and_throttles_email_spam(client):
    user = UserFactory(email="spam_target@example.com")
    first_token = create_password_reset_token(user)
    second_token = create_password_reset_token(user)

    assert verify_reset_token(first_token) is None
    assert verify_reset_token(second_token) is not None
    assert PasswordResetToken.objects.filter(user=user, used_at__isnull=True).count() == 1

    url = reverse("accounts:forgot_password")
    for _ in range(5):
        resp = client.post(url, {"email": user.email})
        assert resp.status_code == 302
    assert len(mail.outbox) == 3


@pytest.mark.django_db
def test_archived_listing_cannot_be_edited(authenticated_client, authenticated_user):
    listing = ListingFactory(author=authenticated_user, status=Listing.Status.ARCHIVED)
    edit_url = reverse("listings:edit", args=[listing.pk])

    assert authenticated_client.get(edit_url).status_code == 403
    assert authenticated_client.post(edit_url, {"title": "Воскрешение"}).status_code == 403


@pytest.mark.django_db
def test_response_status_cannot_be_changed_twice(client):
    resp_obj = ListingResponseFactory(status=ListingResponse.Status.ACCEPTED)
    client.force_login(resp_obj.listing.author)

    res = client.post(
        reverse("listings:response_status", args=[resp_obj.pk]),
        {"status": ListingResponse.Status.REJECTED},
    )
    assert res.status_code == 302
    resp_obj.refresh_from_db()
    assert resp_obj.status == ListingResponse.Status.ACCEPTED
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_listing_title_newlines_sanitized_in_notification_email(client):
    listing = ListingFactory(title="Стол\r\nBcc: evil@example.com")
    buyer = UserFactory(email="clean_buyer@example.com")
    client.force_login(buyer)

    res = client.post(
        reverse("listings:respond", args=[listing.pk]),
        {"contact_info": "@buyer", "message": "Интересует стол"},
    )
    assert res.status_code == 302
    assert len(mail.outbox) == 1
    assert "\r" not in mail.outbox[0].subject
    assert "\n" not in mail.outbox[0].subject
