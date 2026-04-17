from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    LoginRequest,
    ParsedSearchParams,
    RegisterRequest,
    SearchRequest,
    SortOrder,
    SwipeAction,
    SwipeRequest,
)


class TestRegisterRequest:
    def test_valid_payload(self) -> None:
        req = RegisterRequest(email="user@example.com", password="supersecret", name="Alice")
        assert req.email == "user@example.com"

    def test_short_password_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RegisterRequest(email="u@e.com", password="short")

    def test_invalid_email_rejected(self) -> None:
        with pytest.raises(ValidationError):
            RegisterRequest(email="not-an-email", password="supersecret")

    def test_name_optional(self) -> None:
        req = RegisterRequest(email="u@e.com", password="supersecret")
        assert req.name is None


class TestLoginRequest:
    def test_valid_payload(self) -> None:
        req = LoginRequest(email="user@example.com", password="x")
        assert req.password == "x"

    def test_invalid_email_rejected(self) -> None:
        with pytest.raises(ValidationError):
            LoginRequest(email="nope", password="x")


class TestSearchRequest:
    def test_defaults(self) -> None:
        req = SearchRequest(prompt="двушка до 15 млн")
        assert req.limit == 20
        assert req.offset == 0

    def test_limit_bounds(self) -> None:
        with pytest.raises(ValidationError):
            SearchRequest(prompt="ok text", limit=0)
        with pytest.raises(ValidationError):
            SearchRequest(prompt="ok text", limit=101)

    def test_prompt_min_length(self) -> None:
        with pytest.raises(ValidationError):
            SearchRequest(prompt="ab")


class TestSwipeRequest:
    def test_valid_actions(self) -> None:
        like = SwipeRequest(listing_id=1, action="like")  # type: ignore[arg-type]
        assert like.action is SwipeAction.LIKE
        dislike = SwipeRequest(listing_id=1, action="dislike")  # type: ignore[arg-type]
        assert dislike.action is SwipeAction.DISLIKE

    def test_invalid_action_rejected(self) -> None:
        with pytest.raises(ValidationError):
            SwipeRequest(listing_id=1, action="love")  # type: ignore[arg-type]


class TestParsedSearchParams:
    def test_accepts_sort_order_string(self) -> None:
        params = ParsedSearchParams(sort_by="price_asc")  # type: ignore[arg-type]
        assert params.sort_by is SortOrder.PRICE_ASC

    def test_rejects_unknown_sort(self) -> None:
        with pytest.raises(ValidationError):
            ParsedSearchParams(sort_by="random")  # type: ignore[arg-type]

    def test_rejects_negative_price(self) -> None:
        with pytest.raises(ValidationError):
            ParsedSearchParams(min_price=-1)

    def test_list_defaults_isolated(self) -> None:
        """default_factory must not share list instances across objects."""
        a = ParsedSearchParams()
        b = ParsedSearchParams()
        a.districts.append("x")
        assert b.districts == []
