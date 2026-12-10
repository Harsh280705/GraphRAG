"""Logging configuration for the GraphRAG project."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from .settings import BASE_DIR, AppConfig

_config = AppConfig()
logger = logging.getLogger("graphrag")
logger.setLevel(getattr(logging, _config.log_level, logging.INFO))


def _build_formatter() -> logging.Formatter:
    return logging.Formatter(
        fmt="%(asctime)s | %(name)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def _build_handler() -> logging.Handler:
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(_build_formatter())
    return handler


def _build_file_handler() -> logging.Handler | None:
    log_path = Path(_config.log_file)
    if not log_path.is_absolute():
        log_path = BASE_DIR / log_path
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path)
        file_handler.setFormatter(_build_formatter())
        return file_handler
    except OSError:
        return None


def setup_logging() -> None:
    logger.handlers.clear()
    logger.addHandler(_build_handler())
    file_handler = _build_file_handler()
    if file_handler is not None:
        logger.addHandler(file_handler)
    logger.propagate = False


setup_logging()
