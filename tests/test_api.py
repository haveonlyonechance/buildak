from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient


class TestHealthEndpoint:
    async def test_returns_ok(self, client: AsyncClient) -> None:
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestAuthFlow:
    async def test_register_returns_access_token(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/auth/register",
            json={"email": "alice@example.com", "password": "supersecret", "name": "Alice"},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"]

    async def test_register_rejects_duplicate_email(self, client: AsyncClient) -> None:
        payload = {"email": "dup@example.com", "password": "supersecret"}
        first = await client.post("/api/auth/register", json=payload)
        assert first.status_code == 201
        second = await client.post("/api/auth/register", json=payload)
        assert second.status_code == 409

    async def test_register_normalises_email_case(self, client: AsyncClient) -> None:
        await client.post(
            "/api/auth/register",
            json={"email": "Mixed@Example.com", "password": "supersecret"},
        )
        response = await client.post(
            "/api/auth/register",
            json={"email": "mixed@example.com", "password": "supersecret"},
        )
        assert response.status_code == 409

    async def test_login_returns_token_for_valid_creds(self, client: AsyncClient) -> None:
        await client.post(
            "/api/auth/register",
            json={"email": "bob@example.com", "password": "supersecret"},
        )
        response = await client.post(
            "/api/auth/login",
            json={"email": "bob@example.com", "password": "supersecret"},
        )
        assert response.status_code == 200
        assert response.json()["access_token"]

    async def test_login_rejects_wrong_password(self, client: AsyncClient) -> None:
        await client.post(
            "/api/auth/register",
            json={"email": "charlie@example.com", "password": "supersecret"},
        )
        response = await client.post(
            "/api/auth/login",
            json={"email": "charlie@example.com", "password": "wrong-password"},
        )
        assert response.status_code == 401

    async def test_login_rejects_unknown_user(self, client: AsyncClient) -> None:
        response = await client.post(
            "/api/auth/login",
            json={"email": "ghost@example.com", "password": "supersecret"},
        )
        assert response.status_code == 401

    async def test_me_requires_authentication(self, client: AsyncClient) -> None:
        response = await client.get("/api/auth/me")
        assert response.status_code == 401

    async def test_me_returns_user_for_valid_token(self, client: AsyncClient) -> None:
        register = await client.post(
            "/api/auth/register",
            json={"email": "dave@example.com", "password": "supersecret", "name": "Dave"},
        )
        token = register.json()["access_token"]
        response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200
        body = response.json()
        assert body["email"] == "dave@example.com"
        assert body["name"] == "Dave"

    async def test_me_rejects_malformed_token(self, client: AsyncClient) -> None:
        response = await client.get("/api/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
        assert response.status_code == 401


class TestProtectedEndpoints:
    async def test_search_requires_authentication(self, client: AsyncClient) -> None:
        response = await client.post("/api/search", json={"prompt": "двушка до 15 млн"})
        assert response.status_code == 401

    async def test_swipe_requires_authentication(self, client: AsyncClient) -> None:
        response = await client.post("/api/swipe", json={"listing_id": 1, "action": "like"})
        assert response.status_code == 401

    async def test_favorites_requires_authentication(self, client: AsyncClient) -> None:
        response = await client.get("/api/favorites")
        assert response.status_code == 401


class TestSwipeEndpoint:
    async def _register(self, client: AsyncClient, email: str) -> str:
        response = await client.post(
            "/api/auth/register",
            json={"email": email, "password": "supersecret"},
        )
        return response.json()["access_token"]

    @pytest.fixture
    async def auth_headers(self, client: AsyncClient) -> dict[str, str]:
        token = await self._register(client, "swiper@example.com")
        return {"Authorization": f"Bearer {token}"}

    async def test_swipe_accepts_like(
        self, client: AsyncClient, auth_headers: dict[str, str]
    ) -> None:
        response = await client.post(
            "/api/swipe",
            json={"listing_id": 42, "action": "like"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert body["action"] == "like"
        assert body["listing_id"] == 42

    async def test_swipe_rejects_unknown_action(
        self, client: AsyncClient, auth_headers: dict[str, str]
    ) -> None:
        response = await client.post(
            "/api/swipe",
            json={"listing_id": 42, "action": "maybe"},
            headers=auth_headers,
        )
        assert response.status_code == 422


class TestSearchEndpoint:
    async def test_search_calls_parse_prompt(
        self,
        client: AsyncClient,
        mock_parse_prompt: AsyncMock,
    ) -> None:
        register = await client.post(
            "/api/auth/register",
            json={"email": "searcher@example.com", "password": "supersecret"},
        )
        token = register.json()["access_token"]

        response = await client.post(
            "/api/search",
            json={"prompt": "двушка до 15 млн"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200
        body: dict[str, Any] = response.json()
        assert body["results"] == []
        assert body["total"] == 0
        mock_parse_prompt.assert_awaited_once_with("двушка до 15 млн")
