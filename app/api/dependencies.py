from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import RoleEnum
from app.core.security import decode_token, validate_access_token_payload
from app.core.settings import settings
from app.db.session import get_db
from app.exceptions.custom import (
    ForbiddenException,
    NotFoundException,
    UnauthorizedException,
)
from app.models.tenant_model import Tenant
from app.models.user_model import User
from app.repositories.user_repo import UserRepository
from app.utils.helpers import tenant_id_ctx

bearer_scheme = HTTPBearer(auto_error=False)


def require_auth_enabled() -> None:
    """Reject authentication requests when AUTH_ENABLED is disabled."""
    if not settings.AUTH_ENABLED:
        raise NotFoundException(message="Authentication is disabled")


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Validate Bearer access JWT, enforce active user/tenant, and load roles."""
    require_auth_enabled()

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedException(message="Not authenticated")

    try:
        payload = decode_token(credentials.credentials, expected_type="access")
    except ExpiredSignatureError as exc:
        raise UnauthorizedException(message="Access token has expired") from exc
    except InvalidTokenError as exc:
        raise UnauthorizedException(message="Invalid access token") from exc

    token_payload = validate_access_token_payload(payload)
    user_repo = UserRepository(db)

    if settings.TENANCY_ENABLED:
        user = await user_repo.get_by_id_and_tenant_with_roles(
            user_id=token_payload.sub,
            tenant_id=token_payload.tenant_id,
        )
    else:
        user = await user_repo.get_by_id_with_roles(token_payload.sub)

    if user is None:
        raise UnauthorizedException(message="Invalid access token")

    if settings.TENANCY_ENABLED and (user.tenant is None or not user.tenant.is_active):
        raise ForbiddenException(message="Tenant account is disabled")

    if not user.is_active:
        raise ForbiddenException(message="Account is disabled")

    tenant_id_ctx.set(str(user.tenant_id))
    return user


async def get_current_tenant(
    current_user: User = Depends(get_current_user),
) -> Tenant:
    """Return the active tenant associated with the authenticated user."""
    if current_user.tenant is None or not current_user.tenant.is_active:
        raise ForbiddenException(message="Tenant account is disabled")
    return current_user.tenant


def get_user_role_names(user: User) -> list[str]:
    return [ur.role.name for ur in user.user_roles if ur.role is not None]


def require_roles(*allowed_roles: RoleEnum | str) -> Callable[..., User]:
    """Build a FastAPI dependency requiring at least one of the allowed roles."""
    allowed = {str(role) for role in allowed_roles}

    async def _role_checker(
        current_user: User = Depends(get_current_user),
    ) -> User:
        user_roles = set(get_user_role_names(current_user))
        if not (user_roles & allowed):
            raise ForbiddenException(message="Insufficient permissions")
        return current_user

    return _role_checker
