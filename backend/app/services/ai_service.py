from __future__ import annotations

import json
from typing import Any

import httpx
from openai import AsyncOpenAI
from pydantic import ValidationError

from app.core.config import settings
from app.core.logger import get_logger
from app.schemas import ParsedSearchParams

log = get_logger(__name__)

_client: AsyncOpenAI | None = None
_http: httpx.AsyncClient | None = None


def _build_client() -> AsyncOpenAI:
    global _http

    kwargs: dict[str, Any] = {
        "api_key": settings.groq_api_key,
        "base_url": settings.groq_base_url,
    }
    if settings.ai_proxy_url:
        _http = httpx.AsyncClient(proxy=settings.ai_proxy_url)
        kwargs["http_client"] = _http
    return AsyncOpenAI(**kwargs)


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = _build_client()
    return _client


async def close_ai_client() -> None:
    global _client, _http
    if _client is not None:
        await _client.close()
        _client = None
    if _http is not None:
        await _http.aclose()
        _http = None


_SYSTEM_PROMPT = """\
You are a parser of Moscow real-estate search queries in Russian.
Given free-text input, extract structured filters for an SQL query.

Return ONLY valid JSON (no markdown, no explanations):
{
  "rooms": exact number of rooms or null,
  "min_rooms": minimum rooms or null,
  "max_rooms": maximum rooms or null,
  "min_price": minimum price in RUB or null,
  "max_price": maximum price in RUB or null,
  "min_area": minimum area in m^2 or null,
  "max_area": maximum area in m^2 or null,
  "districts": [list of Moscow districts if mentioned],
  "admin_areas": [list from: ЦАО, САО, СВАО, ВАО, ЮВАО, ЮАО, ЮЗАО, ЗАО, СЗАО, ЗелАО, ТиНАО, НАО],
  "developer": developer name or null,
  "sort_by": "price_asc" | "price_desc" | "area_asc" | "area_desc" | null
}

Examples:
- "двушка до 15 млн" -> {"rooms": 2, "max_price": 15000000}
- "студия или однушка не дороже 10 млн" -> {"min_rooms": 0, "max_rooms": 1, "max_price": 10000000}
- "от ПИК в ЦАО" -> {"developer": "ПИК", "admin_areas": ["ЦАО"]}
- "трёшка от 80 м²" -> {"rooms": 3, "min_area": 80}
- "самая дешёвая однушка" -> {"rooms": 1, "sort_by": "price_asc"}

Prices given in millions must be converted to rubles (15 million = 15000000).
"Студия" means 0 rooms. Omit a parameter by returning null.
"""


async def parse_prompt(prompt: str) -> ParsedSearchParams:
    client = _get_client()
    try:
        response = await client.chat.completions.create(
            model=settings.groq_chat_model,
            temperature=0,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content or "{}"
        return ParsedSearchParams.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        log.warning("LLM returned invalid JSON, falling back to empty params: {}", exc)
        return ParsedSearchParams()
    except Exception as exc:
        log.warning("LLM call failed, falling back to empty params: {}", exc)
        return ParsedSearchParams()
