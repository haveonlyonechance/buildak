# Parsers

Расширяемая архитектура для парсеров сайтов недвижимости. Все парсеры пишут
в одну Postgres-БД и одну плоскую таблицу `real_estate_listings`, работа
идёт через сырой SQL поверх `asyncpg`, без ORM.

## Структура

```
core/                     # переиспользуемое ядро
  logger.py               # loguru: консоль + per-site файл с ротацией
  browser.py              # BrowserManager поверх patchright (CSRF, in-page fetch)
  database.py             # DatabaseManager на asyncpg (пул, upsert_listing)
  schema.py               # сырой SQL схемы + готовые запросы
  base_parser.py          # шаблон жизненного цикла BaseParser
  base_config.py          # dataclass-конфиг с дефолтами
  registry.py             # реестр сайтов
  utils.py                # safe_int/float, clean_html, async_retry
  settings.py             # pydantic-settings (env + .env)

sites/                    # по сабпакету на сайт
  novostroy_m/
    __init__.py           # вызывает register(...)
    config.py             # NovostroyMConfig(BaseSiteConfig)
    parser.py             # NovostroyMParser(BaseParser)

tools/traffic_sniff.py    # интерактивный HTTP-сниффер для разведки новых сайтов
main.py                   # CLI: list / init-db / run <site>
```

## Схема БД

Одна таблица на все парсеры, создаётся из сырого SQL в `core/schema.py`.
`UNIQUE (source, name, rooms, area_m2, price_rub)` в паре с
`ON CONFLICT DO UPDATE` делает повторные прогоны идемпотентными: обновляются
изменившиеся поля и `updated_at`, дубликаты не плодятся.

```sql
CREATE TABLE real_estate_listings (
    id              BIGSERIAL PRIMARY KEY,
    name            TEXT        NOT NULL,
    location_group  TEXT,
    admin_area      TEXT,
    district        TEXT,
    developer       TEXT,
    rooms           INTEGER     NOT NULL,
    area_m2         NUMERIC(10, 2) NOT NULL,
    price_rub       BIGINT      NOT NULL,
    price_per_m2    NUMERIC(14, 2),
    source          TEXT        NOT NULL,
    url             TEXT,
    image_urls      TEXT[]      NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_listing UNIQUE (source, name, rooms, area_m2, price_rub)
);
```

## Запуск

```bash
uv sync
uv run patchright install chromium

export DATABASE_URL="postgresql://postgres:postgres@localhost:5432/real_estate"

uv run python main.py init-db
uv run python main.py run novostroy-m

uv run python main.py run novostroy-m --catalog-pages 3
uv run python main.py run novostroy-m --catalog-only
uv run python main.py list
```

Переменные окружения: `LOG_LEVEL`, `LOG_DIR`, `BROWSER_HEADLESS`,
`BROWSER_NO_SANDBOX`, `DATABASE_URL` и группа `MINIO_*`. Полный список в `core/settings.py`.

## Как добавить парсер

Создай `sites/<n>/` из трёх файлов.

**config.py**

```python
from dataclasses import dataclass
from core.base_config import BaseSiteConfig


@dataclass
class CianConfig(BaseSiteConfig):
    name: str = "cian"
    base_url: str = "https://www.cian.ru"


config = CianConfig()
```

**parser.py**

```python
from core.base_parser import BaseParser
from .config import CianConfig


class CianParser(BaseParser):
    config: CianConfig

    async def parse_catalog(self, max_pages=None):
        data = await self.browser.api_request(f"{self.config.base_url}/cat.php?...")
        for item in (data or {}).get("items", []):
            await self.db.upsert_listing(
                name=item["complex_name"],
                location_group=None,
                admin_area=item["okrug"],
                district=item["raion"],
                developer=item["builder"],
                rooms=item["rooms"],
                area_m2=item["area"],
                price_rub=item["price"],
                price_per_m2=item["price"] / item["area"],
                source=self.config.name,
                url=item["url"],
            )
        return len(data.get("items", []))

    async def parse_details(self, limit=None):
        return 0
```

**\_\_init\_\_.py**

```python
from core.registry import register
from .config import config
from .parser import CianParser

register(config.name, CianParser, config)
```

Добавь новый сайт в `sites/__init__.py`:

```python
from . import cian  # noqa: F401
```

В `core/` править ничего не нужно. После этого `python main.py run cian`
работает.
