from datetime import date
from decimal import Decimal

import pytest
from src.models.model_objects.currency_objects import (
    CashAmount,
    ConversionFactorNotFoundError,
)
from src.models.record_keeper import RecordKeeper

DATE = date(2024, 1, 1)


def _create_record_keeper(*rates: tuple[str, int | None]) -> RecordKeeper:
    record_keeper = RecordKeeper()
    for code in dict.fromkeys(code for pair, _ in rates for code in pair.split("/")):
        record_keeper.add_currency(code, 2)
    for pair, rate in rates:
        record_keeper.add_exchange_rate(*pair.split("/"))
        if rate is not None:
            record_keeper.get_exchange_rate(pair).set_rate(DATE, rate)
    return record_keeper


def _get_factors(record_keeper: RecordKeeper, start: str, end: str) -> set[Decimal]:
    """Returns the latest factor and the factor of the day, which should be equal."""

    start_currency = record_keeper.get_currency(start)
    end_currency = record_keeper.get_currency(end)
    return {
        start_currency.get_conversion_factor(end_currency, date_)
        for date_ in (None, DATE)
    }


def test_shortest_route() -> None:
    """The route with the fewest exchange rates is used, not the first one found."""

    long_routes = [
        pair
        for letter in "CDEFGHIJ"
        for pair in (
            (f"AAA/{letter}AA", 1),
            (f"{letter}AA/{letter}BB", 1),
            (f"{letter}BB/ZZZ", 1),
        )
    ]
    record_keeper = _create_record_keeper(*long_routes, ("AAA/KKK", 4), ("KKK/ZZZ", 2))
    assert _get_factors(record_keeper, "AAA", "ZZZ") == {8}
    assert _get_factors(record_keeper, "ZZZ", "AAA") == {Decimal("0.125")}


def test_first_of_equally_long_routes() -> None:
    """The order of exchange rates decides, so that the amounts are the same after each
    start of the app. Both directions use the same route."""

    routes = [
        pair
        for number, letter in enumerate("CDEFGHIJ", start=1)
        for pair in ((f"AAA/{letter}AA", 2**number), (f"{letter}AA/ZZZ", 1))
    ]
    # seen from ZZZ, the last route is the first one
    last = [pair for pair in routes if pair[0].endswith("ZZZ")][::-1]
    record_keeper = _create_record_keeper(
        *[pair for pair in routes if pair not in last], *last
    )
    assert _get_factors(record_keeper, "AAA", "ZZZ") == {2}
    assert _get_factors(record_keeper, "ZZZ", "AAA") == {Decimal("0.5")}


def test_exchange_rates_without_data_are_avoided() -> None:
    """A longer route is used if the shorter one has no data."""

    record_keeper = _create_record_keeper(
        ("AAA/ZZZ", None), ("AAA/BBB", 2), ("BBB/CCC", 3), ("CCC/ZZZ", 1)
    )
    assert _get_factors(record_keeper, "AAA", "ZZZ") == {6}

    record_keeper.get_exchange_rate("AAA/ZZZ").set_rate(DATE, 5)
    assert _get_factors(record_keeper, "AAA", "ZZZ") == {5}


def test_no_route() -> None:
    """The amount is unknown if there is a route without data, otherwise it is
    an error."""

    record_keeper = _create_record_keeper(("AAA/BBB", 2), ("BBB/ZZZ", None))
    record_keeper.add_currency("CCC", 2)
    for factor in _get_factors(record_keeper, "AAA", "ZZZ"):
        assert factor.is_nan()
    for start, end in (("AAA", "CCC"), ("CCC", "AAA")):
        with pytest.raises(ConversionFactorNotFoundError, match=f"{start} to {end}"):
            _get_factors(record_keeper, start, end)


def test_changed_exchange_rates() -> None:
    """Amounts of a day follow each change of the exchange rates."""

    record_keeper = _create_record_keeper(("AAA/BBB", 2), ("BBB/ZZZ", 3))
    target = record_keeper.get_currency("ZZZ")
    amount = CashAmount(10, record_keeper.get_currency("AAA"))
    assert amount.convert(target, DATE).value_rounded == 60

    record_keeper.get_exchange_rate("BBB/ZZZ").set_rate(DATE, 4)
    assert amount.convert(target, DATE).value_rounded == 80

    record_keeper.add_exchange_rate("AAA", "ZZZ")
    record_keeper.get_exchange_rate("AAA/ZZZ").set_rate(DATE, 9)
    assert amount.convert(target, DATE).value_rounded == 90

    record_keeper.remove_exchange_rate("AAA/ZZZ")
    assert amount.convert(target, DATE).value_rounded == 80
