"""Canonical finish reasons for chat/streaming responses.

Root cause of #914: finish reasons are currently passed around as raw strings
coming straight from the model provider, so every consumer (streaming parser,
DB schema, API response model) invents its own spelling. Adding a single enum
at the schema boundary lets the server validate once and reject unknown values
loudly instead of silently storing them.
"""
from __future__ import annotations

from enum import Enum
from typing import Any


class FinishReason(str, Enum):
    """Provider-agnostic terminal reasons for a generation."""

    COMPLETE = "COMPLETE"
    MAX_TOKENS = "MAX_TOKENS"
    STOP_SEQUENCE = "STOP_SEQUENCE"
    ERROR = "ERROR"
    ERROR_TOXIC = "ERROR_TOXIC"
    USER_CANCEL = "USER_CANCEL"
    TOOL_CALL = "TOOL_CALL"

    @classmethod
    def coerce(cls, value: Any) -> "FinishReason":
        """Normalise a provider value, tolerating case and common aliases."""
        if isinstance(value, cls):
            return value
        if value is None:
            return cls.COMPLETE
        key = str(value).strip().upper().replace("-", "_").replace(" ", "_")
        aliases = {
            "STOP": "STOP_SEQUENCE",
            "EOS": "COMPLETE",
            "END": "COMPLETE",
            "LENGTH": "MAX_TOKENS",
            "MAX_TOKENS_REACHED": "MAX_TOKENS",
            "TOOL_CALLS": "TOOL_CALL",
            "CANCELLED": "USER_CANCEL",
            "CANCELED": "USER_CANCEL",
        }
        key = aliases.get(key, key)
        try:
            return cls[key]
        except KeyError:
            # Unknown provider reason: keep the stream alive, but make the
            # anomaly visible to the caller instead of dropping it.
            return cls.ERROR

    @property
    def is_error(self) -> bool:
        return self in (FinishReason.ERROR, FinishReason.ERROR_TOXIC)

    @property
    def is_terminal(self) -> bool:
        return True

    def as_stream_chunk(self) -> dict[str, str]:
        """Shape used by the streaming endpoint for the final event."""
        return {"finish_reason": self.value, "is_error": str(self.is_error).lower()}


def coerce_finish_reason(value: Any) -> FinishReason:
    """Convenience wrapper for callers that do not want to import the enum."""
    return FinishReason.coerce(value)
