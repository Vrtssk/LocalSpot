import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordResetToken


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _rate_limit_cache_key(scope: str, identifier: str) -> str:
    digest = hashlib.sha256(identifier.encode("utf-8")).hexdigest()
    return f"ratelimit:{scope}:{digest}"


def is_rate_limited(scope: str, identifier: str, limit: int) -> bool:
    key = _rate_limit_cache_key(scope, identifier)
    return cache.get(key, 0) >= limit


def record_rate_limit_hit(scope: str, identifier: str, window_seconds: int) -> int:
    key = _rate_limit_cache_key(scope, identifier)
    if cache.add(key, 1, timeout=window_seconds):
        return 1
    try:
        return cache.incr(key)
    except ValueError:
        cache.set(key, 1, timeout=window_seconds)
        return 1


def clear_rate_limit(scope: str, identifier: str) -> None:
    cache.delete(_rate_limit_cache_key(scope, identifier))


def create_password_reset_token(user) -> str:
    raw_token = secrets.token_urlsafe(32)
    now = timezone.now()
    with transaction.atomic():
        PasswordResetToken.objects.filter(
            user=user,
            used_at__isnull=True,
        ).update(used_at=now)
        PasswordResetToken.objects.create(
            user=user,
            token_hash=hash_token(raw_token),
            expires_at=now + timedelta(minutes=PasswordResetToken.TTL_MINUTES),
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
