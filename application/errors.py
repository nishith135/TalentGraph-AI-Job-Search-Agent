"""Safe public errors for the application workflow."""


class ApplicationError(ValueError):
    """A user-safe, non-sensitive application workflow error."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)
