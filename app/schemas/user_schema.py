from uuid import UUID

from pydantic import EmailStr, Field

from app.schemas.common import BaseSchema


class UserBase(BaseSchema):
    email: EmailStr


class UserCreate(UserBase):
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=8, max_length=128)


class UserResponse(UserBase):
    id: UUID
    tenant_id: UUID
    first_name: str
    last_name: str
    is_active: bool
    roles: list[str] = Field(default_factory=list)


class UserUpdate(BaseSchema):
    first_name: str | None = Field(default=None, min_length=1, max_length=50)
    last_name: str | None = Field(default=None, min_length=1, max_length=50)
    phone_number: str | None = Field(default=None, max_length=20)
    avatar_url: str | None = Field(default=None, max_length=500)
    email: EmailStr | None = None
