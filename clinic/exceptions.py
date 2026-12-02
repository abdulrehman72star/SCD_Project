"""Domain-specific exceptions used across the application."""


class ClinicError(Exception):
    """Base class for all application errors."""


class ValidationError(ClinicError):
    """Raised when user input fails validation."""


class NotFoundError(ClinicError):
    """Raised when a requested record does not exist."""


class AuthenticationError(ClinicError):
    """Raised when login credentials are invalid."""


class AuthorizationError(ClinicError):
    """Raised when a user lacks permission for an action."""


class SlotUnavailableError(ClinicError):
    """Raised when a doctor is already booked or outside working hours."""
