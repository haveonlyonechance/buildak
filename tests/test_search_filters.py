from __future__ import annotations

from sqlalchemy.dialects import postgresql

from app.schemas import ParsedSearchParams, SortOrder
from app.services.search_service import build_filters

_PG_DIALECT = postgresql.dialect()


def _compile(conditions: list) -> list[str]:

    return [
        str(c.compile(dialect=_PG_DIALECT, compile_kwargs={"literal_binds": True}))
        for c in conditions
    ]


class TestBuildFilters:
    def test_empty_params_produce_no_conditions(self) -> None:
        assert build_filters(ParsedSearchParams()) == []

    def test_exact_rooms_overrides_min_max(self) -> None:
        params = ParsedSearchParams(rooms=2, min_rooms=1, max_rooms=3)
        sql = " ".join(_compile(build_filters(params)))
        assert "rooms = 2" in sql
        assert ">=" not in sql and "<=" not in sql

    def test_rooms_range_used_when_no_exact(self) -> None:
        params = ParsedSearchParams(min_rooms=1, max_rooms=3)
        sql = " ".join(_compile(build_filters(params)))
        assert "rooms >= 1" in sql
        assert "rooms <= 3" in sql

    def test_price_range(self) -> None:
        params = ParsedSearchParams(min_price=5_000_000, max_price=15_000_000)
        sql = " ".join(_compile(build_filters(params)))
        assert "price_rub >= 5000000" in sql
        assert "price_rub <= 15000000" in sql

    def test_area_range(self) -> None:
        params = ParsedSearchParams(min_area=30.0, max_area=80.0)
        sql = " ".join(_compile(build_filters(params)))
        assert "area_m2 >= 30" in sql
        assert "area_m2 <= 80" in sql

    def test_districts_joined_with_or(self) -> None:
        params = ParsedSearchParams(districts=["Арбат", "Пресня"])
        sql = " ".join(_compile(build_filters(params)))
        assert "Арбат" in sql
        assert "Пресня" in sql
        assert " OR " in sql

    def test_admin_areas_joined_with_or(self) -> None:
        params = ParsedSearchParams(admin_areas=["ЦАО", "ЗАО"])
        sql = " ".join(_compile(build_filters(params)))
        assert "ЦАО" in sql
        assert "ЗАО" in sql

    def test_developer_uses_ilike(self) -> None:
        params = ParsedSearchParams(developer="ПИК")
        sql = " ".join(_compile(build_filters(params)))
        assert "ilike" in sql.lower()
        assert "ПИК" in sql

    def test_combined_produces_all_conditions(self) -> None:
        params = ParsedSearchParams(
            rooms=2,
            max_price=20_000_000,
            admin_areas=["ЦАО"],
            developer="ПИК",
        )
        conditions = build_filters(params)
        assert len(conditions) == 4


class TestSortOrder:
    def test_enum_values_match_api_contract(self) -> None:
        assert SortOrder.PRICE_ASC.value == "price_asc"
        assert SortOrder.PRICE_DESC.value == "price_desc"
        assert SortOrder.AREA_ASC.value == "area_asc"
        assert SortOrder.AREA_DESC.value == "area_desc"
