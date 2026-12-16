from typing import Literal
from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.common import BaseSchema


class RegisterRequest(BaseSchema):
    company_name: str = Field(min_length=3, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)


class LoginRequest(BaseSchema):
    company_slug: str = Field(default="default", min_length=1, max_length=50)
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class LogoutRequest(BaseSchema):
    refresh_token: str = Field(min_length=1)


class RefreshTokenRequest(BaseSchema):
    refresh_token: str = Field(min_length=1)


class TokenResponse(BaseSchema):
    access_token: str
    refresh_token: str | None = None
    token_type: str = Field(default="bearer")


class AccessTokenPayload(BaseSchema):
    sub: UUID
    email: EmailStr
    tenant_id: UUID
    jti: str
    type: Literal["access"]
    exp: int
    iat: int | None = None


class RefreshTokenPayload(BaseSchema):
    sub: UUID
    email: EmailStr
    tenant_id: UUID
    jti: str
    type: Literal["refresh"]
    exp: int
    iat: int | None = None
