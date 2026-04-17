from __future__ import annotations

from datetime import timedelta

import jwt
import pytest
from fastapi import HTTPException

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_token,
    hash_password,
    verify_password,
)


class TestPasswordHashing:
    def test_hash_is_verifiable(self) -> None:
        hashed = hash_password("correct horse battery staple")
        assert verify_password("correct horse battery staple", hashed)

    def test_wrong_password_rejected(self) -> None:
        hashed = hash_password("correct horse battery staple")
        assert not verify_password("wrong password", hashed)

    def test_hash_is_salted(self) -> None:
        """Re-hashing the same password must yield a different digest."""
        assert hash_password("same") != hash_password("same")

    def test_long_password_handled(self) -> None:
        """Passwords over 72 bytes must still hash and verify (bcrypt limit)."""
        password = "x" * 200
        hashed = hash_password(password)
        assert verify_password(password, hashed)
        assert not verify_password("x" * 199, hashed)

    def test_null_bytes_handled(self) -> None:
        """NUL bytes in passwords must not truncate the hash input."""
        password_with_null = "a\x00b"
        hashed = hash_password(password_with_null)
        assert verify_password(password_with_null, hashed)
        assert not verify_password("a", hashed)

    def test_malformed_hash_returns_false(self) -> None:
        assert not verify_password("anything", "not-a-valid-bcrypt-hash")


class TestAccessToken:
    def test_roundtrip(self) -> None:
        token = create_access_token("user-123")
        payload = decode_token(token)
        assert payload["sub"] == "user-123"
        assert "exp" in payload
        assert "iat" in payload

    def test_extra_claims_preserved(self) -> None:
        token = create_access_token("user-123", extra_claims={"role": "admin"})
        payload = decode_token(token)
        assert payload["role"] == "admin"

    def test_expired_token_rejected(self) -> None:
        token = create_access_token("user-123", ttl_minutes=-1)
        with pytest.raises(HTTPException) as exc:
            decode_token(token)
        assert exc.value.status_code == 401
        assert "expired" in exc.value.detail.lower()

    def test_tampered_signature_rejected(self) -> None:
        token = create_access_token("user-123")
        tampered = token[:-4] + ("aaaa" if token[-4:] != "aaaa" else "bbbb")
        with pytest.raises(HTTPException) as exc:
            decode_token(tampered)
        assert exc.value.status_code == 401

    def test_wrong_secret_rejected(self) -> None:
        bogus = jwt.encode(
            {"sub": "user-123", "exp": timedelta(minutes=5).total_seconds() + 10**10},
            "different-secret-of-sufficient-length-xxxxxxxxxxxxxxxx",
            algorithm=settings.jwt_algorithm,
        )
        with pytest.raises(HTTPException):
            decode_token(bogus)
