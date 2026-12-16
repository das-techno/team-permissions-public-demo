from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token_model import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, refresh_token: RefreshToken) -> RefreshToken:

        self.db.add(refresh_token)
        await self.db.flush()
        await self.db.refresh(refresh_token)
        return refresh_token

    async def get_by_jti(self, jti: str) -> RefreshToken | None:

        stmt = select(RefreshToken).where(RefreshToken.jti == jti)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke(self, jti: str) -> None:

        stmt = (
            update(RefreshToken).where(RefreshToken.jti == jti).values(is_revoked=True)
        )
        await self.db.execute(stmt)

    async def revoke_all_for_user(self, user_id: UUID) -> None:

        stmt = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id)
            .values(is_revoked=True)
        )
        await self.db.execute(stmt)

    async def delete_expired(self, now: datetime) -> None:

        stmt = delete(RefreshToken).where(
            RefreshToken.expires_at < now,
        )
        await self.db.execute(stmt)
