import sys
from typing import Any

from loguru import logger


def setup_logging(log_file: str = "logs/engine.log", rotation: str = "10 MB", level: str = "INFO") -> None:
    logger.remove()
    
    import sys
    is_pytest = "pytest" in sys.modules or any("pytest" in arg for arg in sys.argv)
    
    if not is_pytest:
        # Console logger
        logger.add(
            sys.stdout,
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
            level=level,
        )
    
    # File logger (structured)
    logger.add(
        log_file,
        rotation=rotation,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {extra[trace_id]} | {extra[task_id]} | {name}:{function}:{line} - {message}",
        level=level,
        serialize=True,
    )


def get_logger(trace_id: str = "N/A", task_id: str = "N/A") -> Any:
    return logger.bind(trace_id=trace_id, task_id=task_id)
