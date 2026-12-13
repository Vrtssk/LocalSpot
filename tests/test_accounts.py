from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import PasswordResetToken
from apps.accounts.services import create_password_reset_token
from tests.factories import UserFactory

User = get_user_model()


@pytest.mark.django_db
def test_register_ok(client):
    data = {
        "username": "ivan_test",
        "email": "ivan@example.com",
        "city": "Казань",
        "password1": "StrongPass123!",
        "password2": "StrongPass123!",
    }
    resp = client.post(reverse("accounts:register"), data)

    assert resp.status_code == 302
    user = User.objects.get(username="ivan_test")
    assert user.email == "ivan@example.com"
    assert user.check_password("StrongPass123!")


@pytest.mark.django_db
def test_register_duplicate_email(client):
    UserFactory(username="first", email="same@example.com")

    resp = client.post(
        reverse("accounts:register"),
        {
            "username": "second",
            "email": "SAME@example.com",
            "city": "Москва",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )

    assert resp.status_code == 200
    assert "email" in resp.context["form"].errors
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_register_duplicate_username(client):
    UserFactory(username="taken_name", email="one@example.com")

    resp = client.post(
        reverse("accounts:register"),
        {
            "username": "taken_name",
            "email": "two@example.com",
            "city": "",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )

    assert resp.status_code == 200
    assert "username" in resp.context["form"].errors
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_register_invalid_email(client):
    resp = client.post(
        reverse("accounts:register"),
        {
            "username": "badmail",
            "email": "not-an-email",
            "password1": "StrongPass123!",
            "password2": "StrongPass123!",
        },
    )

    assert resp.status_code == 200
    assert "email" in resp.context["form"].errors
    assert not User.objects.filter(username="badmail").exists()


@pytest.mark.django_db
def test_login_and_logout(client):
    user = UserFactory(username="login_check")

    bad_resp = client.post(
        reverse("accounts:login"),
        {"username": user.username, "password": "wrong"},
    )
    assert bad_resp.status_code == 200
    assert "_auth_user_id" not in client.session

    ok_resp = client.post(
        reverse("accounts:login"),
        {"username": user.username, "password": "Test-pass-123!"},
    )
    assert ok_resp.status_code == 302
    assert int(client.session["_auth_user_id"]) == user.pk

    # выход разрешен только через POST
    assert client.get(reverse("accounts:logout")).status_code == 405

    logout_resp = client.post(reverse("accounts:logout"))
    assert logout_resp.status_code == 302
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_profile_redirects_anonymous(client):
    resp = client.get(reverse("accounts:profile"))
    assert resp.status_code == 302
    assert reverse("accounts:login") in resp.url


@pytest.mark.django_db
def test_change_password(authenticated_client, authenticated_user):
    assert authenticated_client.get(reverse("accounts:profile")).status_code == 200

    resp = authenticated_client.post(
        reverse("accounts:change_password"),
        {
            "old_password": "Test-pass-123!",
            "new_password1": "NewPass456!",
            "new_password2": "NewPass456!",
        },
    )
    assert resp.status_code == 302

    authenticated_user.refresh_from_db()
    assert not authenticated_user.check_password("Test-pass-123!")
    assert authenticated_user.check_password("NewPass456!")


@pytest.mark.django_db
def test_forgot_password_sends_email(client):
    user = UserFactory(email="reset@example.com")

    client.post(reverse("accounts:forgot_password"), {"email": "missing@example.com"})
    assert len(mail.outbox) == 0

    resp = client.post(reverse("accounts:forgot_password"), {"email": user.email})
    assert resp.status_code == 302
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == [user.email]
    assert "token=" in mail.outbox[0].body


@pytest.mark.django_db
def test_reset_password_and_reuse_rejected(client):
    user = UserFactory(email="cycle@example.com")

    client.post(reverse("accounts:forgot_password"), {"email": user.email})
    assert len(mail.outbox) == 1

    # вытаскиваем токен прямо из ссылки в письме
    raw_token = mail.outbox[0].body.split("token=")[1].split()[0]

    resp = client.post(
        reverse("accounts:reset_password"),
        {
            "token": raw_token,
            "new_password1": "FreshPass789!",
            "new_password2": "FreshPass789!",
        },
    )
    assert resp.status_code == 302

    user.refresh_from_db()
    assert user.check_password("FreshPass789!")
    assert PasswordResetToken.objects.get(user=user).used_at is not None

    # повторно тот же токен сработать не должен
    second = client.post(
        reverse("accounts:reset_password"),
        {
            "token": raw_token,
            "new_password1": "AnotherPass999!",
            "new_password2": "AnotherPass999!",
        },
    )
    assert second.status_code == 200
    assert second.context["token_invalid"] is True
    user.refresh_from_db()
    assert user.check_password("FreshPass789!")


@pytest.mark.django_db
def test_expired_reset_token(client):
    user = UserFactory(email="old@example.com")
    raw_token = create_password_reset_token(user)
    PasswordResetToken.objects.filter(user=user).update(
        expires_at=timezone.now() - timedelta(minutes=5),
    )

    resp = client.post(
        reverse("accounts:reset_password"),
        {
            "token": raw_token,
            "new_password1": "OtherPass123!",
            "new_password2": "OtherPass123!",
        },
    )

    assert resp.status_code == 200
    assert resp.context["token_invalid"] is True
    user.refresh_from_db()
    assert user.check_password("Test-pass-123!")
