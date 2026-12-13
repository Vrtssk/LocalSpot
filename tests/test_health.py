import pytest
from django.db import OperationalError, connection
from django.template.loader import render_to_string
from django.urls import reverse


# django_db нужен, иначе pytest-django режет доступ к курсору и /health/ отдает 503
@pytest.mark.django_db
def test_health_endpoint_returns_ok(client):
    response = client.get(reverse("core:health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_endpoint_returns_503_on_db_error(client, monkeypatch):
    def fail_cursor():
        raise OperationalError("db unavailable")

    monkeypatch.setattr(connection, "cursor", fail_cursor)

    response = client.get(reverse("core:health"))

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_unknown_url_returns_404(client):
    response = client.get("/non-existent-page-check/")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "template_name",
    ["errors/403.html", "errors/404.html", "errors/500.html"],
)
def test_error_templates_render(template_name):
    html = render_to_string(template_name, {})
    assert html.strip()
