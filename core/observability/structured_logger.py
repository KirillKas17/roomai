import json
import logging
import os
import sys
import time
from typing import Any, Dict, Optional

class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_entry: Dict[str, Any] = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "trace_id": getattr(record, "trace_id", "N/A"),
            "task_id": getattr(record, "task_id", "N/A"),
            "provider": getattr(record, "provider", "N/A"),
            "stage": getattr(record, "stage", "N/A"),
            "duration": getattr(record, "duration", None)
        }
        
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
            
        return json.dumps(log_entry)


def get_structured_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(f"structured.{name}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    
    # Avoid duplicate handlers
    if not logger.handlers:
        os.makedirs("logs", exist_ok=True)
        
        # File handler
        file_handler = logging.FileHandler("logs/engine.log", encoding="utf-8")
        file_handler.setFormatter(JSONFormatter())
        logger.addHandler(file_handler)
        
        # Stream handler (console)
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(JSONFormatter())
        logger.addHandler(stream_handler)
        
    return logger


class StructuredLoggerWrapper:
    """Convenience class to log events with metadata context."""
    def __init__(self, name: str):
        self.logger = get_structured_logger(name)

    def log(
        self,
        level: int,
        msg: str,
        trace_id: str = "N/A",
        task_id: str = "N/A",
        provider: str = "N/A",
        stage: str = "N/A",
        duration: Optional[float] = None
    ):
        extra = {
            "trace_id": trace_id,
            "task_id": task_id,
            "provider": provider,
            "stage": stage,
            "duration": duration
        }
        self.logger.log(level, msg, extra=extra)

    def info(self, msg: str, **kwargs):
        self.log(logging.INFO, msg, **kwargs)

    def warning(self, msg: str, **kwargs):
        self.log(logging.WARNING, msg, **kwargs)

    def error(self, msg: str, **kwargs):
        self.log(logging.ERROR, msg, **kwargs)
