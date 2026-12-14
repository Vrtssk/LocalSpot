from django.conf import settings
from django.db import models


class Report(models.Model):
    class Reason(models.TextChoices):
        SPAM = "spam", "Спам или реклама"
        PROHIBITED = "prohibited", "Запрещённый товар или услуга"
        FRAUD = "fraud", "Мошенничество"
        WRONG_CATEGORY = "wrong_category", "Неверная категория"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        OPEN = "open", "Открыта"
        RESOLVED = "resolved", "Решена"
        DISMISSED = "dismissed", "Отклонена"

    listing = models.ForeignKey(
        "listings.Listing",
        on_delete=models.CASCADE,
        related_name="reports",
        verbose_name="Объявление",
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reports",
        verbose_name="Отправитель",
    )
    reason = models.CharField(
        verbose_name="Причина",
        max_length=24,
        choices=Reason.choices,
    )
    comment = models.CharField(
        verbose_name="Комментарий",
        max_length=400,
        blank=True,
        default="",
    )
    status = models.CharField(
        verbose_name="Статус",
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_reports",
        verbose_name="Модератор",
    )
    resolved_at = models.DateTimeField(
        verbose_name="Дата решения",
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(
        verbose_name="Дата создания",
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Жалоба"
        verbose_name_plural = "Жалобы"
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "reporter"],
                name="uniq_report_per_user_listing",
            ),
        ]

    def __str__(self) -> str:
        return f"Report #{self.pk} on listing {self.listing_id} ({self.reason})"
