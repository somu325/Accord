from typing import Protocol

from ulid import ULID


class IdFactory(Protocol):
    def new(self, prefix: str) -> str: ...


class UlidIdFactory:
    def new(self, prefix: str) -> str:
        return f"{prefix}_{ULID()}"


class SequentialIdFactory:
    def __init__(self) -> None:
        self._next = 1

    def new(self, prefix: str) -> str:
        value = self._next
        self._next += 1
        return f"{prefix}_{value:04d}"
