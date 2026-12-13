from datetime import UTC, datetime, timedelta, timezone
from enum import Enum

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError
from ulid import ULID

from accord_api.domain.clock import FrozenClock, SystemClock
from accord_api.domain.hashing import canonical_json, sha256_hex
from accord_api.domain.ids import SequentialIdFactory, UlidIdFactory
from accord_api.domain.money import CurrencyMismatchError, Money
from accord_api.domain.quantities import Quantity, Unit


@given(st.integers(), st.integers(), st.integers())
def test_money_addition_is_associative(a: int, b: int, c: int) -> None:
    first = Money(amount_minor=a, currency="INR")
    second = Money(amount_minor=b, currency="INR")
    third = Money(amount_minor=c, currency="INR")
    assert (first + second) + third == first + (second + third)
    assert (first + second) - second == first
    assert first + Money.zero("INR") == first


@given(st.integers(), st.integers())
def test_basis_point_rounding_is_within_half_a_minor_unit(amount: int, bp: int) -> None:
    actual = Money(amount_minor=amount, currency="INR").apply_bp(bp).amount_minor
    assert abs(actual * 10_000 - amount * bp) <= 5_000


@pytest.mark.parametrize(("amount", "expected"), [(1, 1), (-1, -1), (3, 2), (-3, -2)])
def test_basis_point_ties_round_away_from_zero(amount: int, expected: int) -> None:
    assert Money(amount_minor=amount, currency="INR").apply_bp(5_000).amount_minor == expected


@pytest.mark.parametrize("value", [1.0, True, "1"])
def test_money_and_quantity_reject_nonintegers(value: object) -> None:
    with pytest.raises(ValidationError):
        Money.model_validate({"amount_minor": value, "currency": "INR"})
    with pytest.raises(ValidationError):
        Quantity.model_validate({"value": value, "unit": "kg"})


def test_money_multiplication_and_mixed_currency_rejection() -> None:
    rupees = Money(amount_minor=15, currency="INR")
    dollars = Money(amount_minor=15, currency="USD")
    assert rupees.multiply(3) == Money(amount_minor=45, currency="INR")
    with pytest.raises(CurrencyMismatchError):
        _ = rupees + dollars
    with pytest.raises(CurrencyMismatchError):
        _ = rupees - dollars


def test_quantity_supports_documented_units_and_rejects_negative_values() -> None:
    assert Quantity(value=0, unit=Unit.KG).model_dump(mode="json") == {"value": 0, "unit": "kg"}
    with pytest.raises(ValidationError):
        Quantity(value=-1, unit=Unit.PIECE)


def test_id_factories() -> None:
    factory = SequentialIdFactory()
    assert factory.new("chg") == "chg_0001"
    assert factory.new("rev") == "rev_0002"
    random_factory = UlidIdFactory()
    prefix, suffix = random_factory.new("chg").split("_")
    assert prefix == "chg"
    assert str(ULID.from_str(suffix)) == suffix


def test_clocks_return_utc() -> None:
    assert SystemClock().now().tzinfo is UTC
    assert FrozenClock().now() == datetime(2026, 12, 7, 4, 30, tzinfo=UTC)
    offset = timezone(timedelta(hours=5, minutes=30))
    assert FrozenClock(datetime(2026, 12, 7, 10, tzinfo=offset)).now() == FrozenClock().now()
    with pytest.raises(ValueError, match="timezone-aware"):
        FrozenClock(datetime(2026, 12, 7))


def test_canonical_json_encodes_domain_values_and_sorts_nested_keys() -> None:
    class Status(Enum):
        DRAFT = "draft"

    instant = FrozenClock().now()
    total = Money(amount_minor=123, currency="INR")
    first = {"total": total, "metadata": {"status": Status.DRAFT, "created": instant}}
    second = {"metadata": {"created": instant, "status": "draft"}, "total": total}
    assert canonical_json(first) == (
        b'{"metadata":{"created":"2026-12-07T04:30:00Z","status":"draft"},'
        b'"total":{"amount_minor":123,"currency":"INR"}}'
    )
    assert sha256_hex(first) == sha256_hex(second)
    assert len(sha256_hex(first)) == 64
    with pytest.raises(ValueError, match="timezone-aware"):
        canonical_json(datetime(2026, 12, 7))


def test_anchored_clock_advances_monotonically_and_ignored_in_prod() -> None:
    from accord_api.config import Settings
    from accord_api.domain.clock import AnchoredClock

    anchor = datetime(2026, 12, 4, 4, 30, tzinfo=UTC)
    clock = AnchoredClock(anchor)
    t1 = clock.now()
    t2 = clock.now()
    assert t1 >= anchor
    assert t2 >= t1
    assert t1.tzinfo == UTC
    with pytest.raises(ValueError, match="timezone-aware"):
        AnchoredClock(datetime(2026, 12, 4))

    prod_settings = Settings(accord_env="prod", demo_clock_anchor=anchor)
    assert prod_settings.demo_clock_anchor is None
