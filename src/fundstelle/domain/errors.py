"""Domain error classes. Messages are German because the operator reads them."""


class FundstelleError(Exception):
    """Base class of all expected errors."""


class UnreadableDocumentError(FundstelleError):
    """The source file cannot be read as text."""


class InvalidDocumentError(FundstelleError):
    """The document or its metadata violates a rule."""


class UnknownDocumentError(FundstelleError):
    """No document has the given key."""


class InvalidQuestionError(FundstelleError):
    """The question is too short or too long (FR-EN-05). Not an abstention."""


class UnknownTopicError(FundstelleError):
    """No life situation has the given key."""


class LanguageModelError(FundstelleError):
    """The language model gave no usable result (FR-AN-05). `code` is an `ErrorCode` value."""

    code = "model_unavailable"


class ModelUnavailableError(LanguageModelError):
    """No connection, or the provider failed."""


class ModelTimeoutError(LanguageModelError):
    code = "model_timeout"


class QuotaExhaustedError(LanguageModelError):
    """The provider or the own daily limit refuses further calls."""

    code = "quota_exhausted"


class NoRecordingError(LanguageModelError):
    """Replay knows no recording for the question and has no fallback."""

    code = "no_recording"
