from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_auth_enabled
from app.db.session import get_db
from app.schemas.auth_schema import (
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    TokenResponse,
)
from app.schemas.response import ApiResponse
from app.schemas.user_schema import UserResponse
from app.services.auth_service import AuthService

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
    dependencies=[Depends(require_auth_enabled)],
)


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=ApiResponse[UserResponse],
)
async def register(
    register_data: RegisterRequest,
    db: AsyncSession = Depends(get_db),
):
    service = AuthService(db)
    return await service.register(register_data)


@router.post(
    "/login",
    response_model=ApiResponse[TokenResponse],
)
async def login(
    login_data: LoginRequest,
    db: AsyncSession = Depends(get_db),
):
    service = AuthService(db)
    return await service.login(login_data)


@router.post(
    "/logout",
    response_model=ApiResponse[None],
)
async def logout(
    logout_data: LogoutRequest,
    db: AsyncSession = Depends(get_db),
):
    service = AuthService(db)
    return await service.logout(logout_data)


@router.post(
    "/refresh",
    response_model=ApiResponse[TokenResponse],
)
async def refresh(
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    service = AuthService(db)
    return await service.refresh_token(refresh_data)
