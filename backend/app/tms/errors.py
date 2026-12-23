class TMSError(Exception):
    """Base class for every TMS failure."""


class TMSRejected(TMSError):
    """The TMS understood the request and said no (4xx). Retrying will not help."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.message = message


class TMSUnavailable(TMSError):
    """All retries failed.

    For a write, the outcome is unknown: it may have been applied and only the
    response lost. Try again later with the SAME idempotency key.
    """
