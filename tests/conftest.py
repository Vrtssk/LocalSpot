import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client


# изолируем медиа, почту и кэш, чтобы тесты не засоряли локальную среду и не влияли друг на друга
@pytest.fixture(autouse=True)
def isolated_test_environment(settings, tmp_path):
    media_dir = tmp_path / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    settings.MEDIA_ROOT = str(media_dir)
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def authenticated_user(db):
    user_model = get_user_model()
    return user_model.objects.create_user(
        username="test_user",
        email="user@example.com",
        password="Test-pass-123!",
        city="Москва",
    )


@pytest.fixture
def authenticated_client(authenticated_user):
    client = Client()
    client.force_login(authenticated_user)
    return client


@pytest.fixture
def moderator_client(db):
    client = Client()
    user_model = get_user_model()
    mod = user_model.objects.create_user(
        username="test_mod",
        email="mod@example.com",
        password="Test-pass-123!",
        role="moderator",
        city="Москва",
    )
    client.force_login(mod)
    return client
