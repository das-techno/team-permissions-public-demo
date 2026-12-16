from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_role_model import UserRole


class UserRoleRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def assign_role(
        self,
        user_id: UUID,
        role_id: UUID,
    ) -> UserRole:

        user_role = UserRole(
            user_id=user_id,
            role_id=role_id,
        )

        self.db.add(user_role)
        await self.db.flush()
        await self.db.refresh(user_role)
        return user_role
