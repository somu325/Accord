from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class CurrencyMismatchError(ValueError):
    """Raised when combining amounts denominated in different currencies."""


class Money(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    amount_minor: Annotated[int, Field(strict=True)]
    currency: Annotated[str, Field(strict=True, pattern=r"^[A-Z]{3}$")]

    def __add__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(amount_minor=self.amount_minor + other.amount_minor, currency=self.currency)

    def __sub__(self, other: Money) -> Money:
        self._require_same_currency(other)
        return Money(amount_minor=self.amount_minor - other.amount_minor, currency=self.currency)

    def multiply(self, qty: int) -> Money:
        if isinstance(qty, bool) or not isinstance(qty, int):
            raise TypeError("Quantity must be an integer")
        return Money(amount_minor=self.amount_minor * qty, currency=self.currency)

    def apply_bp(self, bp: int) -> Money:
        if isinstance(bp, bool) or not isinstance(bp, int):
            raise TypeError("Basis points must be an integer")
        product = self.amount_minor * bp
        rounded = (abs(product) + 5_000) // 10_000
        return Money(amount_minor=-rounded if product < 0 else rounded, currency=self.currency)

    @classmethod
    def zero(cls, currency: str) -> Money:
        return cls(amount_minor=0, currency=currency)

    def _require_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise CurrencyMismatchError(f"Cannot combine {self.currency} and {other.currency}")
