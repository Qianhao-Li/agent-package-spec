"""Public error types for Agent Package operations."""


class AgentPackageError(Exception):
    """Base error raised for an invalid or unsafe package."""


class ArchiveSafetyError(AgentPackageError):
    """Raised when an archive violates safe handling rules."""


class SchemaValidationError(AgentPackageError):
    """Raised when JSON metadata does not satisfy its schema."""


class IntegrityError(AgentPackageError):
    """Raised when declared content and embedded bytes disagree."""
