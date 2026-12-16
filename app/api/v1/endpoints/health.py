from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.db.session import get_db

router = APIRouter()
logger = get_logger(__name__)


@router.get("/health")
async def health():
    return {
        "status": "healthy",
        "message": "Application is running",
    }


@router.get("/health/ready")
async def readiness(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Database readiness check failed")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "message": "Database connection unavailable",
            },
        )
    return {
        "status": "ready",
        "message": "Application and database are ready",
    }
