class LedgerError(Exception):
    """Base exception for all domain-level ledger errors."""


class InvalidTransferError(LedgerError):
    """Raised when a transfer request is malformed or violates a business rule."""


class IdempotencyConflictError(LedgerError):
    """Raised when an idempotency key is reused with a different payload hash."""


class AccountNotFoundError(LedgerError):
    """Raised when a referenced source or destination account does not exist."""


class InactiveAccountError(LedgerError):
    """Raised when a referenced account is frozen or closed."""


class CurrencyMismatchError(LedgerError):
    """Raised when the transfer currency does not match an account's currency."""