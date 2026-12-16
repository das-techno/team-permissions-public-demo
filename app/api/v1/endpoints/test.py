from fastapi import APIRouter, Depends

from app.api.dependencies import get_current_user, get_user_role_names
from app.models.user_model import User
from app.schemas.response import ApiResponse
from app.schemas.user_schema import UserResponse

router = APIRouter()


@router.get("/me", response_model=ApiResponse[UserResponse])
async def me(
    current_user: User = Depends(get_current_user),
):
    return ApiResponse[UserResponse](
        message="Current user retrieved",
        data=UserResponse(
            id=current_user.id,
            tenant_id=current_user.tenant_id,
            email=current_user.email,
            first_name=current_user.first_name,
            last_name=current_user.last_name,
            is_active=current_user.is_active,
            roles=get_user_role_names(current_user),
        ),
    )
