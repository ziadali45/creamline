"""Typed errors with stable codes.

Exit-code contract, applied by every command handler:
0 = answered, 1 = negative or partial answer (not found, conflict,
refused transition, permission), 2 = unusable input or environment
(validation, malformed values, missing database, bad configuration).
Nothing is silently clamped, zeroed, or corrected: invalid input
fails loudly with one of these errors and a stable machine code.
"""

from __future__ import annotations


class CreamlineError(Exception):
    """Base error carrying a stable code and the process exit status."""

    exit_status = 1

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def as_dict(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


class ValidationError(CreamlineError):
    """Caller supplied a value the domain cannot accept."""

    exit_status = 2


class NotFoundError(CreamlineError):
    """A named record, entity, or command does not exist."""

    exit_status = 1


class ConflictError(CreamlineError):
    """The request conflicts with current state (uniqueness, version)."""

    exit_status = 1


class TransitionError(CreamlineError):
    """A lifecycle transition is not allowed from the current state."""

    exit_status = 1


class PermissionDeniedError(CreamlineError):
    """The actor's role, credential, or token scope refuses the action."""

    exit_status = 1


class EnvironmentError_(CreamlineError):
    """The environment is unusable: database, files, or configuration."""

    exit_status = 2


def validation(code: str, message: str) -> ValidationError:
    return ValidationError(code, message)


def not_found(what: str, key: str) -> NotFoundError:
    return NotFoundError("not_found", f"{what} {key!r} does not exist")


def conflict(code: str, message: str) -> ConflictError:
    return ConflictError(code, message)
