# LocalSpot

## 1. Описание проекта

LocalSpot - веб-платформа локальных объявлений на Django и PostgreSQL. Пользователи регистрируются, управляют профилем и публикуют объявления с указанием категории, типа сделки, цены и адреса.

Стек: Python 3.12, Django, PostgreSQL 16, Docker Compose, Mailpit, pytest-django, ruff.

## 2. Что уже реализовано

- Инфраструктура на Docker Compose (`web`, PostgreSQL 16, Mailpit), проверка состояния `GET /health/` и базовые страницы ошибок `403`, `404`, `500`.
- Аккаунты (`accounts.User` с ролями), регистрация, вход и выход через POST, профиль, смена пароля и сброс пароля по одноразовому токену через Mailpit.
- Каталог и CRUD объявлений (`Category`, `Listing`, `ListingResponse`): поиск, фильтрация, сортировка, пагинация и проверка прав автора.
- Автотесты на `pytest-django`, проверка стиля через `ruff` и CI в GitHub Actions.

## 3. Локальный запуск

Скопируйте пример переменных окружения и поднимите контейнеры:

```bash
cp .env.example .env
docker compose up --build -d
```

При старте `web` автоматически прогоняются `manage.py check` и миграции (`manage.py migrate --noinput`).

Локальные адреса:

- Приложение: `http://localhost:8000/`
- Проверка БД: `http://localhost:8000/health/`
- Mailpit (перехват писем): `http://localhost:8025/`

Остановка контейнеров:

```bash
docker compose down
```

## 4. Тесты и линтер

Запуск тестов внутри контейнера:

```bash
docker compose exec web pytest
```

Проверка линтера, форматирования и миграций:

```bash
docker compose exec web ruff check .
docker compose exec web ruff format --check .
docker compose exec web python manage.py makemigrations --check --dry-run
```
