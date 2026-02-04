import logging
import json
from datetime import datetime, timezone
from typing import Any, Dict


class JSONFormatter(logging.Formatter):
    """Simple JSON formatter for structured logs.

    Emits a compact JSON object per log record with fields:
    - timestamp (ISO UTC)
    - level
    - logger
    - message
    - pathname, lineno (optional)
    - any extra fields passed via `extra` dict
    """

    def format(self, record: logging.LogRecord) -> str:
        base: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Include source location when available
        if hasattr(record, "pathname"):
            base["pathname"] = record.pathname
        if hasattr(record, "lineno"):
            base["lineno"] = record.lineno

        # Merge any extra attributes (those not in LogRecord defaults)
        defaults = set(vars(logging.LogRecord("", "", "", 0, "", (), None)).keys())
        extras = {k: v for k, v in record.__dict__.items() if k not in defaults}
        # Remove the message already captured
        extras.pop("msg", None)
        extras.pop("args", None)
        if extras:
            base["extra"] = extras

        return json.dumps(base, ensure_ascii=False)


def configure_logging(verbose: bool = False) -> None:
    """Configure root logger for structured JSON output.

    Call this early in the program (e.g., in `main`) with the verbosity flag.
    """
    level = logging.DEBUG if verbose else logging.INFO
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())

    root = logging.getLogger()
    # Remove existing handlers to avoid duplicate logs
    for h in list(root.handlers):
        root.removeHandler(h)
    root.setLevel(level)
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
