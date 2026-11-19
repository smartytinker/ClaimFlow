"""Logging configuration.

A single human-readable format is used locally. Structured JSON logging and
request correlation are added in the reliability phase; keeping this module
small now avoids configuring loggers in two places later.
"""

import logging
import sys


def configure_logging(level: str = "INFO") -> None:
    resolved_level = getattr(logging, level.upper(), logging.INFO)

    root = logging.getLogger()
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z",
        )
    )
    root.addHandler(handler)
    root.setLevel(resolved_level)

    # Uvicorn installs its own handlers at import time; align its levels with
    # the application rather than leaving duplicate handlers enabled.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True
