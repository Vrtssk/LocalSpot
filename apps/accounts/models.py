import hashlib
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        USER = "user", "Пользователь"
        MODERATOR = "moderator", "Модератор"
        ADMIN = "admin", "Администратор"

    email = models.EmailField(verbose_name="Email", unique=True)
    role = models.CharField(
        verbose_name="Роль",
        max_length=20,
        choices=Role.choices,
        default=Role.USER,
    )
    city = models.CharField(
        verbose_name="Город",
        max_length=100,
        blank=True,
        default="",
    )
    created_at = models.DateTimeField(verbose_name="Дата регистрации", auto_now_add=True)

    def __str__(self) -> str:
        return self.username


class PasswordResetToken(models.Model):
    TTL_MINUTES = 30

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"PasswordResetToken(user={self.user_id}, expires_at={self.expires_at})"

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def default_expires_at(cls):
        return timezone.now() + timedelta(minutes=cls.TTL_MINUTES)

    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()
