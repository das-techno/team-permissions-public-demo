from typing import Any

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.settings import get_settings

_engine: AsyncEngine | None = None


def create_engine_from_settings() -> AsyncEngine:
    """Build an AsyncEngine configured from current application settings."""
    cfg = get_settings()
    kwargs: dict[str, Any] = {
        "echo": cfg.DB_ECHO,
        "pool_pre_ping": cfg.DB_POOL_PRE_PING,
    }
    if not cfg.DATABASE_URL.startswith("sqlite"):
        kwargs["pool_size"] = cfg.DB_POOL_SIZE
        kwargs["max_overflow"] = cfg.DB_MAX_OVERFLOW
    return create_async_engine(cfg.DATABASE_URL, **kwargs)


def get_engine() -> AsyncEngine:
    """Return the lazily initialized global AsyncEngine."""
    global _engine
    if _engine is None:
        _engine = create_engine_from_settings()
    return _engine


async def close_db() -> None:
    """Dispose the global AsyncEngine on shutdown."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None


class _LazyEngine:
    def __getattr__(self, name: str) -> Any:
        return getattr(get_engine(), name)


engine: AsyncEngine = _LazyEngine()  # type: ignore[assignment]
