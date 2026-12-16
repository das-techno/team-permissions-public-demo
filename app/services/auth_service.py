import hmac
from datetime import timedelta
from typing import NoReturn
from uuid import uuid4

from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from slugify import slugify
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import RoleEnum
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_refresh_token,
    validate_refresh_token_payload,
    verify_password,
)
from app.core.settings import settings
from app.exceptions.custom import (
    AppException,
    BadRequestException,
    ConflictException,
    ForbiddenException,
    InternalServerException,
    UnauthorizedException,
)
from app.models.refresh_token_model import RefreshToken
from app.models.tenant_model import Tenant
from app.models.user_model import User
from app.repositories import (
    RefreshTokenRepository,
    RoleRepository,
    TenantRepository,
    UserRepository,
    UserRoleRepository,
)
from app.schemas.auth_schema import (
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.response import ApiResponse
from app.schemas.user_schema import UserResponse
from app.utils.helpers import ensure_utc, utc_now

logger = get_logger(__name__)


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)
        self.refresh_token_repo = RefreshTokenRepository(db)
        self.tenant_repo = TenantRepository(db)
        self.user_role_repo = UserRoleRepository(db)
        self.role_repo = RoleRepository(db)

    async def _rollback(self) -> None:
        await self.db.rollback()

    def _handle_token_exception(self, exc: Exception) -> NoReturn:
        if isinstance(exc, ExpiredSignatureError):
            logger.warning("Refresh token is expired")
            raise UnauthorizedException(
                message="Refresh token has expired",
            ) from exc

        if isinstance(exc, InvalidTokenError):
            logger.warning("Refresh token is invalid")
            raise UnauthorizedException(
                message="Invalid refresh token",
            ) from exc

        raise exc

    async def _get_or_create_default_tenant(self) -> Tenant:
        slug = settings.DEFAULT_TENANT_SLUG
        tenant = await self.tenant_repo.get_by_slug(slug)
        if tenant is None:
            tenant = Tenant(name=settings.APP_NAME, slug=slug)
            tenant = await self.tenant_repo.create(tenant)
        return tenant

    async def register(
        self,
        register_data: RegisterRequest,
    ) -> ApiResponse[UserResponse]:
        normalized_email = register_data.email.strip().lower()
        if len(register_data.password) < settings.PASSWORD_MIN_LENGTH:
            msg = f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters"
            raise BadRequestException(message=msg)

        try:
            logger.info("Processing registration request")

            if settings.TENANCY_ENABLED:
                slug = slugify(register_data.company_name)
                if len(slug) < 2:
                    raise BadRequestException(
                        message=(
                            "Company name must contain at least "
                            "2 alphanumeric characters"
                        )
                    )

                existing_tenant = await self.tenant_repo.get_by_slug(slug)
                if existing_tenant:
                    logger.warning(
                        "Registration failed: company already exists | slug=%s",
                        slug,
                    )
                    raise ConflictException(message="Company already exists")

                tenant = Tenant(
                    name=register_data.company_name.strip(),
                    slug=slug,
                )
                tenant = await self.tenant_repo.create(tenant)
            else:
                tenant = await self._get_or_create_default_tenant()

            existing_user = await self.user_repo.get_by_email_and_tenant(
                email=normalized_email,
                tenant_id=tenant.id,
            )
            if existing_user:
                raise ConflictException(message="User already exists")

            hashed_password = hash_password(register_data.password)

            user = User(
                tenant_id=tenant.id,
                email=normalized_email,
                hashed_password=hashed_password,
                first_name=register_data.first_name.strip(),
                last_name=register_data.last_name.strip(),
            )
            user = await self.user_repo.create(user)

            admin_role = await self.role_repo.get_by_name(RoleEnum.ADMIN)
            if admin_role is None:
                logger.error("Admin role not found in database")
                raise InternalServerException(message="Admin role not found")

            await self.user_role_repo.assign_role(
                user_id=user.id,
                role_id=admin_role.id,
            )

            await self.db.commit()

            logger.info(
                "User registered successfully | tenant_id=%s | user_id=%s",
                tenant.id,
                user.id,
            )

        except AppException:
            await self._rollback()
            raise

        except IntegrityError as exc:
            await self._rollback()
            logger.warning("Registration conflict during database commit")
            raise ConflictException(message="Company or email already exists") from exc

        except Exception:
            await self._rollback()
            logger.exception("User registration failed")
            raise

        return ApiResponse[UserResponse](
            message="User registered successfully",
            data=UserResponse(
                id=user.id,
                tenant_id=user.tenant_id,
                email=user.email,
                first_name=user.first_name,
                last_name=user.last_name,
                is_active=user.is_active,
                roles=[RoleEnum.ADMIN.value],
            ),
        )

    async def login(self, login_data: LoginRequest) -> ApiResponse[TokenResponse]:
        normalized_email = login_data.email.strip().lower()
        target_slug = (
            login_data.company_slug.strip()
            if settings.TENANCY_ENABLED
            else settings.DEFAULT_TENANT_SLUG
        )

        try:
            logger.info("Processing login request | slug=%s", target_slug)

            tenant = await self.tenant_repo.get_by_slug(target_slug)
            if tenant is None:
                logger.warning("Login failed: invalid tenant | slug=%s", target_slug)
                raise UnauthorizedException(message="Invalid credentials")

            if not tenant.is_active:
                logger.warning(
                    "Login failed: tenant is deactivated | tenant_id=%s",
                    tenant.id,
                )
                raise ForbiddenException(message="Tenant account is disabled")

            user = await self.user_repo.get_by_email_and_tenant(
                email=normalized_email,
                tenant_id=tenant.id,
            )
            if user is None or not verify_password(
                login_data.password,
                user.hashed_password,
            ):
                logger.warning(
                    "Login failed: invalid credentials | tenant_id=%s",
                    tenant.id,
                )
                raise UnauthorizedException(message="Invalid credentials")

            if not user.is_active:
                logger.warning(
                    "Login failed: account is deactivated | user_id=%s",
                    user.id,
                )
                raise ForbiddenException(message="Account is disabled")

            jti = str(uuid4())
            base_payload = {
                "sub": str(user.id),
                "tenant_id": str(user.tenant_id),
                "email": user.email,
            }

            access_token = create_access_token(base_payload)
            refresh_token = create_refresh_token({**base_payload, "jti": jti})

            refresh_ttl = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
            refresh = RefreshToken(
                user_id=user.id,
                jti=jti,
                token_hash=hash_refresh_token(refresh_token),
                expires_at=utc_now() + refresh_ttl,
                is_revoked=False,
            )
            await self.refresh_token_repo.create(refresh)
            await self.db.commit()

            logger.info(
                "User logged in successfully | tenant_id=%s | user_id=%s",
                tenant.id,
                user.id,
            )

        except AppException:
            await self._rollback()
            raise

        except Exception:
            await self._rollback()
            logger.exception("Unexpected error during login")
            raise

        return ApiResponse[TokenResponse](
            message="Login successful",
            data=TokenResponse(
                access_token=access_token,
                refresh_token=refresh_token,
                token_type="bearer",  # noqa: S106
            ),
        )

    async def _validate_refresh_token(
        self,
        token: str,
    ) -> tuple[RefreshToken, User, str]:
        payload = decode_token(token, expected_type="refresh")
        refresh_payload = validate_refresh_token_payload(payload)

        jti = refresh_payload.jti
        user_id = refresh_payload.sub
        tenant_id = refresh_payload.tenant_id

        stored_refresh_token = await self.refresh_token_repo.get_by_jti(jti)
        if stored_refresh_token is None:
            logger.warning("Refresh token not found | jti=%s", jti)
            raise UnauthorizedException(message="Invalid refresh token")

        user = await self.user_repo.get_by_id_and_tenant_with_roles(
            user_id=user_id,
            tenant_id=tenant_id,
        )
        if user is None:
            logger.warning("User not found for refresh token | user_id=%s", user_id)
            raise UnauthorizedException(message="Invalid refresh token")

        if settings.TENANCY_ENABLED and (
            user.tenant is None or not user.tenant.is_active
        ):
            logger.warning(
                "Refresh failed: tenant is disabled | tenant_id=%s",
                tenant_id,
            )
            raise ForbiddenException(message="Tenant account is disabled")

        if not user.is_active:
            logger.warning("Refresh failed: account is disabled | user_id=%s", user.id)
            raise ForbiddenException(message="Account is disabled")

        if stored_refresh_token.is_revoked:
            logger.warning(
                "Refresh token reuse detected; revoking sessions | user_id=%s | jti=%s",
                user_id,
                jti,
            )
            await self.refresh_token_repo.revoke_all_for_user(user_id)
            # Commit revocation before raising so outer rollback does not undo it
            await self.db.commit()
            raise UnauthorizedException(message="Refresh token has been revoked")

        if ensure_utc(stored_refresh_token.expires_at) < utc_now():
            logger.warning("Refresh token has expired | jti=%s", jti)
            raise UnauthorizedException(message="Refresh token has expired")

        incoming_hash = hash_refresh_token(token)
        if not hmac.compare_digest(stored_refresh_token.token_hash, incoming_hash):
            logger.warning("Refresh token hash mismatch | jti=%s", jti)
            raise UnauthorizedException(message="Invalid refresh token")

        return stored_refresh_token, user, jti

    async def refresh_token(
        self,
        request: RefreshTokenRequest,
    ) -> ApiResponse[TokenResponse]:
        try:
            logger.info("Refreshing access token")

            _, user, jti = await self._validate_refresh_token(request.refresh_token)

            base_payload = {
                "sub": str(user.id),
                "email": user.email,
                "tenant_id": str(user.tenant_id),
            }

            access_token = create_access_token(base_payload)
            new_jti = str(uuid4())
            new_refresh_token = create_refresh_token({**base_payload, "jti": new_jti})

            refresh_ttl = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
            new_refresh = RefreshToken(
                user_id=user.id,
                jti=new_jti,
                token_hash=hash_refresh_token(new_refresh_token),
                expires_at=utc_now() + refresh_ttl,
                is_revoked=False,
            )

            await self.refresh_token_repo.create(new_refresh)
            await self.refresh_token_repo.revoke(jti)
            await self.db.commit()

            logger.info("Refresh token rotated | old_jti=%s | new_jti=%s", jti, new_jti)

        except AppException:
            await self._rollback()
            raise

        except (ExpiredSignatureError, InvalidTokenError) as exc:
            await self._rollback()
            self._handle_token_exception(exc)

        except Exception:
            await self._rollback()
            logger.exception("Unexpected error while refreshing token")
            raise

        return ApiResponse[TokenResponse](
            message="Token refreshed successfully",
            data=TokenResponse(
                access_token=access_token,
                refresh_token=new_refresh_token,
                token_type="bearer",  # noqa: S106
            ),
        )

    async def logout(self, request: LogoutRequest) -> ApiResponse[None]:
        try:
            logger.info("Processing logout request")

            _, user, jti = await self._validate_refresh_token(request.refresh_token)
            await self.refresh_token_repo.revoke(jti)
            await self.db.commit()

            logger.info(
                "User logged out successfully | user_id=%s | jti=%s",
                user.id,
                jti,
            )

        except AppException:
            await self._rollback()
            raise

        except (ExpiredSignatureError, InvalidTokenError) as exc:
            await self._rollback()
            self._handle_token_exception(exc)

        except Exception:
            await self._rollback()
            logger.exception("Unexpected error during logout")
            raise

        return ApiResponse[None](message="Logged out successfully")
