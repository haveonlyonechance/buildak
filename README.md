# Buildak

Агрегатор новостроек Москвы с поиском на естественном языке. LLM разбирает
свободный текст в структурированные фильтры, бэкенд гонит обычный SQL по
плоской таблице объявлений. Ни эмбеддингов, ни векторной БД.

```
"Двушка до 20 млн в ЦАО"
  -> {rooms: 2, max_price: 20000000, admin_areas: ["ЦАО"]}
  -> SELECT ... WHERE rooms = 2 AND price_rub <= 20000000 AND admin_area ILIKE '%ЦАО%'
  -> карточки в свайп-ленте
```

## Стек

- Backend: FastAPI, SQLAlchemy async, PostgreSQL, Groq (Llama 3.3 70B)
- Frontend: React 18, TypeScript, Vite
- Парсеры: Patchright (форк Playwright), MinIO для картинок
- Инфра: Docker Compose, uv workspace

## Структура

```
buildak/
  backend/              FastAPI-сервис
    app/
      api/              роутеры: auth, search, listings, swipe
      core/             config, database, security, logger
      models/           SQLAlchemy ORM
      schemas/          Pydantic request/response
      services/         ai_service, search_service, swipe_service
      main.py           точка входа FastAPI
    alembic/            миграции
  frontend/             React SPA
  parsers/              скраперы сайтов (отдельный workspace-член)
  docker/               init-скрипты для контейнеров
  docker-compose.yml
  pyproject.toml        корень uv workspace
```

## Требования

Docker, Docker Compose v2 и [uv](https://docs.astral.sh/uv/).

## Установка

```bash
cp .env.example .env

#   GROQ_API_KEY=gsk_...            # https://console.groq.com
#   JWT_SECRET=$(python -c "import secrets; print(secrets.token_hex(32))")

uv sync --all-packages     
```

## Запуск

```bash
docker compose up -d --build
```

-Frontend: http://localhost:3000
- Backend API: http://localhost:8000 (docs: `/docs`)
- MinIO console: http://localhost:9001

Бэкенд на старте выполняет `alembic upgrade head` - это dev-костыль.
В продакшене миграции нужно катить отдельным джобом до раскатки нового образа.

## Парсеры

Парсеры - это batch-джобы, а не сервисы. Запускаются вручную:

```bash
docker compose run --rm parsers list
docker compose run --rm parsers run novostroy-m
docker compose run --rm parsers run novostroy-m --catalog-pages 3 --catalog-only
```

## Локальная разработка бэкенда

```bash
cd backend
uv sync
cp ../.env .env

uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

## Проверки

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```
