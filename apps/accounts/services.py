import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordResetToken


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_password_reset_token(user) -> str:
    raw_token = secrets.token_urlsafe(32)
    PasswordResetToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        expires_at=timezone.now() + timedelta(minutes=PasswordResetToken.TTL_MINUTES),
    )
    return raw_token


def verify_reset_token(raw_token: str) -> PasswordResetToken | None:
    if not raw_token:
        return None
    return (
        PasswordResetToken.objects.select_related("user")
        .filter(
            token_hash=hash_token(raw_token),
            used_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .first()
    )


def consume_reset_token(token_obj: PasswordResetToken, new_password: str) -> None:
    with transaction.atomic():
        now = timezone.now()
        updated = PasswordResetToken.objects.filter(
            pk=token_obj.pk,
            used_at__isnull=True,
            expires_at__gt=now,
        ).update(used_at=now)
        if updated == 0:
            raise ValueError("Токен сброса пароля уже использован или истёк.")
        token_obj.used_at = now
        user = token_obj.user
        user.set_password(new_password)
        user.save(update_fields=["password"])


def send_password_reset_email(user, reset_url: str) -> None:
    subject = "Сброс пароля в LocalSpot"
    message = (
        f"Здравствуйте, {user.username}!\n\n"
        "Вы запросили сброс пароля на платформе LocalSpot.\n"
        f"Перейдите по ссылке (действительна {PasswordResetToken.TTL_MINUTES} минут):\n"
        f"{reset_url}\n\n"
        "Если вы не запрашивали сброс пароля, просто проигнорируйте это письмо.\n"
    )
    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
