# LocalSpot

## 1. Описание проекта

LocalSpot — веб-платформа локальных объявлений с интерактивной картой на Django и PostgreSQL. Пользователи регистрируются, управляют профилем, размещают объявления с указанием категории, типа сделки, цены и геокоординат, ищут предложения в каталоге и обмениваются откликами с email-уведомлениями.

**Стек технологий:** Python 3.12, Django, PostgreSQL 16, Bootstrap 5.3, Leaflet.js (OpenStreetMap), Docker Compose, Mailpit, pytest-django, factory_boy, ruff, GitHub Actions CI.

## 2. Реализованные функции

- **Инфраструктура и устойчивость:** контейнеризация на Docker Compose (`web`, `db` PostgreSQL 16, `mailpit`), проверка доступности `GET /health/` с проверкой БД, страницы ошибок `403`, `404`, `500`.
- **Аккаунты и аутентификация:** кастомная модель `accounts.User` с ролями (`user`, `moderator`, `admin`), регистрация, вход и выход через `POST`, личный кабинет (`/profile/`), смена пароля, восстановление пароля по одноразовому токену с TTL через Mailpit (`http://localhost:8025/`).
- **Каталог и CRUD объявлений:** создание, просмотр, редактирование и архивация (`POST`) объявлений с проверкой прав автора (защита от IDOR `403`, скрытие черновиков/отклонённых `404`), серверная валидация форм, поиск (`q`), фильтрация по `slug` категории, типу сделки и цене, сортировка (`newest`, `price_asc`, `price_desc`), пагинация по 12 объявлений с сохранением всех GET-параметров.
- **Карта и отклики:** JSON-эндпоинт маркеров `GET /map/markers/` с фильтрацией по `bbox`, отклики покупателей (`ListingResponse`) с уникальностью на пару покупатель/объявление, смена статуса отклика продавцом («Принят» / «Отклонён») и отправка уведомлений в Mailpit.
- **Контроль качества:** идемпотентное наполнение стартовых категорий (`python manage.py seed_data`), автотесты (`pytest-django` + `factory_boy`), линтер/форматтер `ruff` и CI в GitHub Actions.

## 3. Локальный запуск

1. Скопируйте файл переменных окружения и поднимите контейнеры:

```bash
cp .env.example .env
docker compose up --build -d
```

При старте сервиса `web` автоматически выполняются `manage.py check` и миграции (`manage.py migrate --noinput`).

2. Заполните стартовые категории (команда идемпотентна — повторный запуск безопасен):

```bash
docker compose exec web python manage.py seed_data
```

3. Откройте локальные адреса:

- Приложение: `http://localhost:8000/`
- Проверка здоровья и БД: `http://localhost:8000/health/`
- Mailpit (перехват писем): `http://localhost:8025/`

Остановка контейнеров:

```bash
docker compose down
```

## 4. Запуск тестов и проверка качества

Запуск полного набора автотестов внутри контейнера:

```bash
docker compose exec web pytest -v
```

Проверка линтера, форматирования и отсутствия неучтённых миграций:

```bash
docker compose exec web ruff check .
docker compose exec web ruff format --check .
docker compose exec web python manage.py makemigrations --check --dry-run
```
