import re
from collections.abc import Mapping

from pydantic import JsonValue

_REDACTED = "[REDACTED]"
_PRIVATE_KEY = re.compile(r"token|secret|password|api[_-]?key|authorization|audio", re.IGNORECASE)
_EMAIL = re.compile(r"\b[\w.!#$%&'*+/=?^_\x60{|}~-]+@[\w-]+(?:\.[\w-]+)+\b")
_PHONE = re.compile(r"(?<![\w+])\+?\(?\d(?:[(). -]{0,3}\d){9,14}(?!\w)")


def redact(details: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
    """Copy audit details, masking sensitive fields and contact data."""
    return {
        key: _REDACTED if _PRIVATE_KEY.search(key) else _redact_value(value)
        for key, value in details.items()
    }


def _redact_value(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return redact(value)
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, str):
        return _PHONE.sub(_REDACTED, _EMAIL.sub(_REDACTED, value))
    return value
