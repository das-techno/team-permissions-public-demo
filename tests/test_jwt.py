from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from jwt.exceptions import InvalidTokenError

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    validate_access_token_payload,
    validate_refresh_token_payload,
    verify_password,
)
from app.core.settings import settings
from app.exceptions.custom import UnauthorizedException
from app.utils.helpers import utc_now


def test_password_hashing_and_verification() -> None:
    raw = "StrongPass123!"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("WrongPass123!", hashed) is False


def test_refresh_token_hashing_is_deterministic() -> None:
    token = "sample-refresh-token"
    assert hash_refresh_token(token) == hash_refresh_token(token)
    assert len(hash_refresh_token(token)) == 64


def test_access_and_refresh_token_type_enforcement() -> None:
    claims = {
        "sub": str(uuid4()),
        "tenant_id": str(uuid4()),
        "email": "user@example.com",
    }
    access = create_access_token(claims)
    refresh = create_refresh_token(claims)

    access_payload = decode_token(access, expected_type="access")
    validated_access = validate_access_token_payload(access_payload)
    assert str(validated_access.sub) == claims["sub"]
    assert validated_access.type == "access"

    refresh_payload = decode_token(refresh, expected_type="refresh")
    validated_refresh = validate_refresh_token_payload(refresh_payload)
    assert str(validated_refresh.sub) == claims["sub"]
    assert validated_refresh.type == "refresh"

    # Prevent token type confusion
    with pytest.raises(InvalidTokenError):
        decode_token(refresh, expected_type="access")

    with pytest.raises(InvalidTokenError):
        decode_token(access, expected_type="refresh")


def test_expired_token_rejected() -> None:
    expired_payload = {
        "sub": str(uuid4()),
        "tenant_id": str(uuid4()),
        "email": "user@example.com",
        "jti": str(uuid4()),
        "type": "access",
        "exp": utc_now() - timedelta(minutes=1),
    }
    token = jwt.encode(
        expired_payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    with pytest.raises(InvalidTokenError):
        decode_token(token, expected_type="access")


def test_invalid_payload_raises_unauthorized() -> None:
    with pytest.raises(UnauthorizedException):
        validate_access_token_payload({"sub": "not-a-uuid"})
    with pytest.raises(UnauthorizedException):
        validate_refresh_token_payload({"sub": "not-a-uuid"})
