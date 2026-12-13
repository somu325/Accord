import hashlib
import json
from datetime import UTC, date, datetime
from enum import Enum

from .money import Money


def _encode(value: object) -> object:
    if isinstance(value, Money):
        return value.model_dump()
    if isinstance(value, datetime):
        if value.utcoffset() is None:
            raise ValueError("Canonical JSON requires timezone-aware datetimes")
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    raise TypeError(f"Cannot encode {type(value).__name__} as canonical JSON")


def canonical_json(obj: object) -> bytes:
    return json.dumps(
        obj,
        default=_encode,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(obj: object) -> str:
    return hashlib.sha256(canonical_json(obj)).hexdigest()
