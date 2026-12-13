import factory
from django.contrib.auth import get_user_model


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
