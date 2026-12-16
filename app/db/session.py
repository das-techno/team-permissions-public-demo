from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.database import get_engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return an async_sessionmaker bound to the current engine."""
    return async_sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a scoped AsyncSession per request."""
    session_factory = get_session_factory()
    async with session_factory() as db:
        yield db
