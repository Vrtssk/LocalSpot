import uuid

from django.conf import settings
from django.db import models


class Category(models.Model):
    name = models.CharField(verbose_name="Название", max_length=80, unique=True)
    slug = models.SlugField(verbose_name="Slug", max_length=80, unique=True)
    icon = models.CharField(verbose_name="Иконка", max_length=40, blank=True, default="")

    class Meta:
        ordering = ["name"]
        verbose_name = "Категория"
        verbose_name_plural = "Категории"

    def __str__(self) -> str:
        return self.name


class Listing(models.Model):
    class DealType(models.TextChoices):
        SELL = "sell", "Продам"
        BUY = "buy", "Куплю"
        SERVICE = "service", "Услуга"
        FREE = "free", "Отдам даром"

    class Status(models.TextChoices):
        DRAFT = "draft", "Черновик"
        PENDING_MODERATION = "pending_moderation", "На модерации"
        PUBLISHED = "published", "Опубликовано"
        REJECTED = "rejected", "Отклонено"
        ARCHIVED = "archived", "В архиве"

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="listings",
        verbose_name="Автор",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="listings",
        verbose_name="Категория",
    )
    title = models.CharField(verbose_name="Заголовок", max_length=140)
    description = models.TextField(verbose_name="Описание")
    deal_type = models.CharField(
        verbose_name="Тип сделки",
        max_length=16,
        choices=DealType.choices,
    )
    price = models.DecimalField(
        verbose_name="Цена",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    address_text = models.CharField(verbose_name="Адрес", max_length=200)
    latitude = models.FloatField(verbose_name="Широта")
    longitude = models.FloatField(verbose_name="Долгота")
    status = models.CharField(
        verbose_name="Статус",
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING_MODERATION,
    )
    rejection_reason = models.CharField(
        verbose_name="Причина отклонения",
        max_length=300,
        blank=True,
        default="",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_listings",
        verbose_name="Модератор",
    )
    reviewed_at = models.DateTimeField(verbose_name="Дата проверки", null=True, blank=True)
    created_at = models.DateTimeField(verbose_name="Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField(verbose_name="Дата обновления", auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Объявление"
        verbose_name_plural = "Объявления"
        indexes = [
            models.Index(
                fields=["status", "category", "-created_at"],
                name="idx_listing_stat_cat_created",
            ),
            models.Index(
                fields=["status", "latitude", "longitude"],
                name="idx_listing_stat_lat_lng",
            ),
            models.Index(fields=["author"], name="idx_listing_author"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(price__isnull=True) | models.Q(price__gte=0),
                name="chk_listing_price_non_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(latitude__gte=-90.0) & models.Q(latitude__lte=90.0),
                name="chk_listing_latitude_range",
            ),
            models.CheckConstraint(
                condition=models.Q(longitude__gte=-180.0) & models.Q(longitude__lte=180.0),
                name="chk_listing_longitude_range",
            ),
        ]

    def __str__(self) -> str:
        return self.title


def listing_image_upload_to(instance, filename: str) -> str:
    return f"listings/{instance.listing_id}/{uuid.uuid4().hex}.jpg"


class ListingImage(models.Model):
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="images",
        verbose_name="Объявление",
    )
    image = models.ImageField(
        verbose_name="Фотография",
        upload_to=listing_image_upload_to,
    )
    sort_order = models.PositiveSmallIntegerField(verbose_name="Порядок", default=0)
    created_at = models.DateTimeField(verbose_name="Дата загрузки", auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "Фотография объявления"
        verbose_name_plural = "Фотографии объявлений"

    def __str__(self) -> str:
        return f"Image #{self.pk} for listing {self.listing_id}"


class ListingResponse(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Ожидает"
        ACCEPTED = "accepted", "Принят"
        REJECTED = "rejected", "Отклонён"

    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="responses",
        verbose_name="Объявление",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="responses",
        verbose_name="Покупатель",
    )
    offered_price = models.DecimalField(
        verbose_name="Предложенная цена",
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    contact_info = models.CharField(verbose_name="Контактные данные", max_length=120)
    message = models.CharField(verbose_name="Сообщение", max_length=500)
    status = models.CharField(
        verbose_name="Статус",
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(verbose_name="Дата создания", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Отклик"
        verbose_name_plural = "Отклики"
        constraints = [
            models.UniqueConstraint(
                fields=["listing", "buyer"],
                name="uniq_response_per_buyer_listing",
            ),
            models.CheckConstraint(
                condition=models.Q(offered_price__isnull=True) | models.Q(offered_price__gte=0),
                name="chk_response_price_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"Response #{self.pk} on {self.listing_id} by {self.buyer_id}"
