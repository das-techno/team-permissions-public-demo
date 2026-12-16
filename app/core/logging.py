import json
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.core.settings import get_settings
from app.utils.helpers import (
    method_ctx,
    path_ctx,
    request_id_ctx,
    tenant_id_ctx,
    utc_now,
)

CONSOLE_FORMAT = (
    "%(asctime)s | "
    "%(levelname)s | "
    "request_id=%(request_id)s | "
    "tenant_id=%(tenant_id)s | "
    "%(method)s %(path)s | "
    "%(name)s | "
    "%(message)s"
)


class RequestContextFilter(logging.Filter):
    """Inject request-scoped context variables into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get("-")
        record.method = method_ctx.get("-")
        record.path = path_ctx.get("-")
        record.tenant_id = tenant_id_ctx.get("-")
        return True


class JsonLogFormatter(logging.Formatter):
    """Format log records as single-line JSON for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": utc_now().isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "tenant_id": getattr(record, "tenant_id", "-"),
            "method": getattr(record, "method", "-"),
            "path": getattr(record, "path", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    """Configure structured stdout logging and optional rotating file output."""
    cfg = get_settings()
    level = getattr(logging, cfg.LOG_LEVEL, logging.INFO)

    formatter: logging.Formatter
    if cfg.LOG_FORMAT == "console":
        formatter = logging.Formatter(fmt=CONSOLE_FORMAT, datefmt="%Y-%m-%d %H:%M:%S")
    else:
        formatter = JsonLogFormatter()

    context_filter = RequestContextFilter()

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(context_filter)

    handlers: list[logging.Handler] = [stream_handler]

    if cfg.LOG_TO_FILE:
        log_path = Path(cfg.LOG_FILE_PATH)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_path,
            mode="a",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(context_filter)
        handlers.append(file_handler)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.setLevel(level)
    for handler in handlers:
        root_logger.addHandler(handler)

    # Keep uvicorn access logs quiet when LoggingMiddleware logs requests
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
