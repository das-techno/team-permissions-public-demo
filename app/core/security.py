import hashlib
from datetime import timedelta
from typing import Any, Literal
from uuid import uuid4

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from pydantic import ValidationError

from app.core.logging import get_logger
from app.core.settings import settings
from app.exceptions.custom import UnauthorizedException
from app.schemas.auth_schema import AccessTokenPayload, RefreshTokenPayload
from app.utils.helpers import utc_now

_password_hash = PasswordHash.recommended()
logger = get_logger(__name__)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return _password_hash.verify(plain_password, hashed_password)


def _build_token_claims(
    data: dict[str, Any],
    *,
    token_type: Literal["access", "refresh"],
    expires_delta: timedelta,
) -> dict[str, Any]:
    now = utc_now()
    to_encode = data.copy()
    to_encode.setdefault("jti", str(uuid4()))
    to_encode.update(
        {
            "iat": now,
            "exp": now + expires_delta,
            "type": token_type,
        }
    )
    if settings.JWT_ISSUER:
        to_encode["iss"] = settings.JWT_ISSUER
    if settings.JWT_AUDIENCE:
        to_encode["aud"] = settings.JWT_AUDIENCE
    return to_encode


def create_access_token(data: dict[str, Any]) -> str:
    payload = _build_token_claims(
        data,
        token_type="access",  # noqa: S106
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(data: dict[str, Any]) -> str:
    payload = _build_token_claims(
        data,
        token_type="refresh",  # noqa: S106
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(
    token: str,
    *,
    expected_type: Literal["access", "refresh"] | None = None,
) -> dict[str, Any]:
    decode_options: dict[str, Any] = {
        "require": ["exp", "sub", "type"],
    }
    kwargs: dict[str, Any] = {
        "algorithms": [settings.ALGORITHM],
        "options": decode_options,
    }
    if settings.JWT_ISSUER:
        kwargs["issuer"] = settings.JWT_ISSUER
    if settings.JWT_AUDIENCE:
        kwargs["audience"] = settings.JWT_AUDIENCE

    payload = jwt.decode(token, settings.SECRET_KEY, **kwargs)
    if expected_type is not None and payload.get("type") != expected_type:
        raise InvalidTokenError(f"Unexpected token type; expected {expected_type}")
    return payload


def validate_access_token_payload(payload: dict[str, Any]) -> AccessTokenPayload:
    try:
        return AccessTokenPayload.model_validate(payload)
    except ValidationError as exc:
        logger.warning(
            "Access token payload validation failed | error_count=%s",
            len(exc.errors()),
        )
        raise UnauthorizedException(message="Invalid access token") from exc


def validate_refresh_token_payload(payload: dict[str, Any]) -> RefreshTokenPayload:
    try:
        return RefreshTokenPayload.model_validate(payload)
    except ValidationError as exc:
        logger.warning(
            "Refresh token payload validation failed | error_count=%s",
            len(exc.errors()),
        )
        raise UnauthorizedException(message="Invalid refresh token") from exc
