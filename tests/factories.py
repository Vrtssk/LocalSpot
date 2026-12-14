from decimal import Decimal

import factory
from django.contrib.auth import get_user_model

from apps.listings.models import Category, Listing, ListingResponse


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = get_user_model()
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda obj: f"{obj.username}@example.com")
    role = "user"
    city = "Москва"
    # через factory.django.Password хэш сохраняется сразу при создании, без отдельного save()
    password = factory.django.Password("Test-pass-123!")


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f"Категория {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")
    icon = ""


class ListingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Listing

    author = factory.SubFactory(UserFactory)
    category = factory.SubFactory(CategoryFactory)
    title = factory.Sequence(lambda n: f"Объявление #{n}")
    description = "Подробное описание тестового объявления для проверки каталога."
    deal_type = Listing.DealType.SELL
    price = Decimal("1500.00")
    address_text = "Москва, ул. Тверская, 1"
    latitude = 55.7558
    longitude = 37.6173
    status = Listing.Status.PUBLISHED


class ListingResponseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ListingResponse

    listing = factory.SubFactory(ListingFactory)
    buyer = factory.SubFactory(UserFactory)
    offered_price = Decimal("1200.00")
    contact_info = "@buyer_test"
    message = "Готов обсудить покупку и забрать сегодня."
    status = ListingResponse.Status.PENDING
