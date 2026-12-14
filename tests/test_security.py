import re
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.accounts.models import PasswordResetToken
from apps.accounts.services import create_password_reset_token, verify_reset_token
from apps.listings.models import Listing, ListingResponse
from apps.listings.services import update_response_status
from tests.factories import ListingFactory, ListingResponseFactory, UserFactory


def _strip_csrf(html: str) -> str:
    return re.sub(
        r'name="csrfmiddlewaretoken" value="[^"]+"',
        'name="csrfmiddlewaretoken" value="TOKEN"',
        html,
    )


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
def test_login_rate_limited_no_authenticate_and_no_password_oracle(client):
    user = UserFactory(username="bruteforce_target")
    url = reverse("accounts:login")
    for _ in range(10):
        resp = client.post(url, {"username": user.username, "password": "wrong"})
        assert resp.status_code == 200

    with patch("django.contrib.auth.forms.authenticate") as mock_auth:
        right_resp = client.post(url, {"username": user.username, "password": "Test-pass-123!"})
        wrong_resp = client.post(url, {"username": user.username, "password": "still-wrong"})

    mock_auth.assert_not_called()
    assert right_resp.status_code == 429
    assert wrong_resp.status_code == 429
    assert "_auth_user_id" not in client.session
    assert right_resp.context["form"].is_bound is False
    assert wrong_resp.context["form"].is_bound is False
    assert _strip_csrf(right_resp.content.decode()) == _strip_csrf(wrong_resp.content.decode())


@pytest.mark.django_db
def test_login_rate_limited_per_ip_across_usernames(client):
    target = UserFactory(username="spray_victim")
    url = reverse("accounts:login")
    for idx in range(20):
        resp = client.post(url, {"username": f"spray_user_{idx}", "password": "wrong"})
        assert resp.status_code == 200

    with patch("django.contrib.auth.forms.authenticate") as mock_auth:
        blocked = client.post(url, {"username": target.username, "password": "Test-pass-123!"})

    mock_auth.assert_not_called()
    assert blocked.status_code == 429
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_register_throttles_failed_attempts_and_does_not_leak_email(client):
    existing = UserFactory(username="taken_reg", email="taken@example.com")
    url = reverse("accounts:register")
    for idx in range(10):
        resp = client.post(
            url,
            {
                "username": existing.username,
                "email": f"enum_{idx}@example.com",
                "city": "Минск",
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )
        assert resp.status_code == 200

    blocked = client.post(
        url,
        {
            "username": "new_user_after_limit",
            "email": existing.email,
            "city": "Минск",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )
    assert blocked.status_code == 429
    assert blocked.context["form"].is_bound is False
    assert "уже зарегистрирован" not in blocked.content.decode()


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
def test_archived_listing_cannot_be_edited_and_hidden_in_profile(
    authenticated_client,
    authenticated_user,
):
    active_listing = ListingFactory(author=authenticated_user, status=Listing.Status.PUBLISHED)
    archived_listing = ListingFactory(author=authenticated_user, status=Listing.Status.ARCHIVED)
    edit_url = reverse("listings:edit", args=[archived_listing.pk])

    assert authenticated_client.get(edit_url).status_code == 403
    assert authenticated_client.post(edit_url, {"title": "Воскрешение"}).status_code == 403

    profile_resp = authenticated_client.get(reverse("accounts:profile"))
    assert profile_resp.status_code == 200
    html = profile_resp.content.decode()
    assert reverse("listings:edit", args=[active_listing.pk]) in html
    assert edit_url not in html


@pytest.mark.django_db
def test_response_status_atomic_against_stale_concurrent_update(client):
    resp_obj = ListingResponseFactory(status=ListingResponse.Status.PENDING)
    # имитируем параллельный запрос, уже обновивший статус в БД, пока в памяти ещё pending
    ListingResponse.objects.filter(pk=resp_obj.pk).update(status=ListingResponse.Status.ACCEPTED)

    with pytest.raises(ValidationError):
        update_response_status(resp_obj, resp_obj.listing.author, ListingResponse.Status.REJECTED)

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
