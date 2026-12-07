class DomainError(Exception):
    """Base class for domain errors raised by services."""

    def __init__(self, message: str = "") -> None:
        """
        Initialize the error.

        :param message: human readable description.
        """
        super().__init__(message)
        self.message = message


class PermissionDenied(DomainError):  # noqa: N818
    """Actor is not allowed to perform the action."""


class NotFoundError(DomainError):
    """Requested resource does not exist or is not visible to the actor."""

    def __init__(self, resource: str) -> None:
        """
        Initialize the error.

        :param resource: name of the missing resource.
        """
        super().__init__(f"{resource} not found")
        self.resource = resource


class ConflictError(DomainError):
    """Action conflicts with the current state."""


class ValidationError(DomainError):
    """Input violates a domain rule."""


class RateLimitedError(DomainError):
    """Too many attempts in a time window."""


class ServiceUnavailableError(DomainError):
    """A needed capability is not configured or not reachable."""


class GenerationRejected(ValidationError):  # noqa: N818
    """A generated exercise failed verification and must be regenerated."""
