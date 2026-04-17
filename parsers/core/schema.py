from __future__ import annotations

SCHEMA_SQL: str = """
CREATE TABLE IF NOT EXISTS real_estate_listings (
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

CREATE INDEX IF NOT EXISTS idx_listings_source     ON real_estate_listings (source);
CREATE INDEX IF NOT EXISTS idx_listings_developer  ON real_estate_listings (developer);
CREATE INDEX IF NOT EXISTS idx_listings_admin_area ON real_estate_listings (admin_area);
CREATE INDEX IF NOT EXISTS idx_listings_name       ON real_estate_listings (name);
CREATE INDEX IF NOT EXISTS idx_listings_rooms      ON real_estate_listings (rooms);
CREATE INDEX IF NOT EXISTS idx_listings_price      ON real_estate_listings (price_rub);

CREATE TABLE IF NOT EXISTS parse_logs (
    id              BIGSERIAL PRIMARY KEY,
    site            TEXT        NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at     TIMESTAMPTZ,
    status          TEXT        NOT NULL DEFAULT 'running',
    total_pages     INTEGER,
    total_items     INTEGER,
    items_parsed    INTEGER     NOT NULL DEFAULT 0,
    details_parsed  INTEGER     NOT NULL DEFAULT 0,
    errors          INTEGER     NOT NULL DEFAULT 0,
    error_log       JSONB
);

CREATE INDEX IF NOT EXISTS idx_parse_logs_site ON parse_logs (site);
"""

UPSERT_LISTING_SQL: str = """
INSERT INTO real_estate_listings (
    name, location_group, admin_area, district, developer,
    rooms, area_m2, price_rub, price_per_m2, source, url, image_urls
) VALUES (
    $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12
)
ON CONFLICT ON CONSTRAINT uq_listing DO UPDATE SET
    location_group = EXCLUDED.location_group,
    admin_area     = EXCLUDED.admin_area,
    district       = EXCLUDED.district,
    developer      = EXCLUDED.developer,
    price_per_m2   = EXCLUDED.price_per_m2,
    url            = EXCLUDED.url,
    image_urls     = EXCLUDED.image_urls,
    updated_at     = now()
RETURNING id;
"""

INSERT_PARSE_LOG_SQL: str = """
INSERT INTO parse_logs (site) VALUES ($1) RETURNING id;
"""

FINISH_PARSE_LOG_SQL: str = """
UPDATE parse_logs
   SET finished_at = now(),
       status      = $2
 WHERE id = $1;
"""

# `{field}` is expanded with str.format at call time. The field name must come
# from ALLOWED_COUNTER_FIELDS; DatabaseManager.increment_parse_log enforces that.
INCREMENT_PARSE_LOG_SQL: str = """
UPDATE parse_logs
   SET {field} = COALESCE({field}, 0) + $2
 WHERE id = $1;
"""

ALLOWED_COUNTER_FIELDS: frozenset[str] = frozenset(
    {"items_parsed", "details_parsed", "errors", "total_pages", "total_items"}
)
