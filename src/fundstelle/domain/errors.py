"""Domain error classes. Messages are German because the operator reads them."""


class FundstelleError(Exception):
    """Base class of all expected errors."""


class UnreadableDocumentError(FundstelleError):
    """The source file cannot be read as text."""


class InvalidDocumentError(FundstelleError):
    """The document or its metadata violates a rule."""


class UnknownDocumentError(FundstelleError):
    """No document has the given key."""
