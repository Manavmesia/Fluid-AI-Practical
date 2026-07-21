"""Cross-cutting helpers: logging, timing, ids, filenames."""

import logging
import re
import time
import uuid
from contextlib import contextmanager
from typing import Iterator


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter(
                "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
                datefmt="%H:%M:%S",
            )
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def new_request_id() -> str:
    return uuid.uuid4().hex[:12]


def safe_filename(text: str, request_id: str, extension: str = "docx") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")[:40]
    slug = slug or "document"
    return f"{slug}_{request_id}.{extension}"


@contextmanager
def timer() -> Iterator[dict]:
    """Context manager yielding a dict that gets an 'elapsed_seconds' key on exit."""
    result: dict = {}
    start = time.perf_counter()
    try:
        yield result
    finally:
        result["elapsed_seconds"] = round(time.perf_counter() - start, 3)
