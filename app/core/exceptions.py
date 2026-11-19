"""Application-level exceptions with safe HTTP representations."""

from typing import Any


class AppError(Exception):
    """Base class for expected, client-facing application errors.

    Handlers translate these into a stable JSON error envelope instead of
    leaking tracebacks or driver messages.
    """

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, details: Any | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
