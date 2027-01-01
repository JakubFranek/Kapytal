from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import requests
from src.models.online_quotes.functions import QuoteUpdateError, get_latest_quote
from src.models.user_settings import user_settings


class FakeResponse:
    def __init__(self, data: object) -> None:
        self._data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> object:
        return self._data


def _timestamp(day: int) -> int:
    time_zone = user_settings.settings.time_zone
    return int(datetime(2024, 1, day, 12, tzinfo=time_zone).timestamp())


def _chart(result: object) -> dict[str, Any]:
    return {"chart": {"result": result, "error": None}}


def _result(*closes: float | None) -> list[dict[str, Any]]:
    """The first price is from January 1st, the second one from January 2nd, ..."""

    return [
        {
            "timestamp": [_timestamp(day) for day in range(1, len(closes) + 1)],
            "indicators": {"quote": [{"close": list(closes)}]},
        }
    ]


def _set_response(monkeypatch: pytest.MonkeyPatch, data: object) -> list[str]:
    """Replaces the download. Returns a list to which requested URLs are added."""

    urls: list[str] = []

    def get(url: str, **_: object) -> FakeResponse:
        urls.append(url)
        return FakeResponse(data)

    monkeypatch.setattr(requests, "get", get)
    return urls


@pytest.mark.parametrize(
    ("close", "expected"),
    [
        (0.041234567, "0.04123457"),
        (0.0041, "0.0041"),
        (0.000012345678, "0.00001234568"),
        (1.0822510719299316, "1.082251"),
        (24.725000381469727, "24.725"),
        (189.97000122070312, "189.97"),
        (190.0, "190.00"),
        (612345.6875, "612345.69"),
        (1512345.678, "1512345.68"),
        (20, "20.00"),
    ],
)
def test_get_latest_quote_precision(
    monkeypatch: pytest.MonkeyPatch, close: float, expected: str
) -> None:
    """Seven digits are kept, but at least two decimals. Digits which are only noise
    of the conversion between number formats are removed."""

    urls = _set_response(monkeypatch, _chart(_result(close)))

    date_, quote = get_latest_quote("ABC")

    assert date_ == date(2024, 1, 1)
    assert isinstance(quote, Decimal)
    assert str(quote) == str(Decimal(expected))
    assert urls == ["https://query1.finance.yahoo.com/v8/finance/chart/ABC"]


def test_get_latest_quote_skips_missing_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    """The date belongs to the returned price if the latest price is missing."""

    _set_response(monkeypatch, _chart(_result(1.5, 2.5, None)))

    assert get_latest_quote("ABC") == (date(2024, 1, 2), Decimal("2.5"))


@pytest.mark.parametrize(
    ("quoted_in", "currency", "expected"),
    [
        ("GBp", "GBP", "1.265"),  # as sent for VOD.L on 2026-12-30
        ("ZAc", "ZAR", "1.265"),
        ("ILA", "ILS", "1.265"),
        ("GBP", "GBP", "126.5"),
        ("EUR", "EUR", "126.5"),
        ("EUR", None, "126.5"),
    ],
)
def test_get_latest_quote_currency(
    monkeypatch: pytest.MonkeyPatch, quoted_in: str, currency: str | None, expected: str
) -> None:
    """Some exchanges quote in pence or cents, which are converted to the currency."""

    meta = {"currency": quoted_in}
    _set_response(monkeypatch, _chart([_result(126.5)[0] | {"meta": meta}]))

    assert get_latest_quote("ABC", currency)[1] == Decimal(expected)


@pytest.mark.parametrize(
    "extra", [{"meta": {"currency": "USD"}}, {"meta": {"currency": None}}, {}]
)
def test_get_latest_quote_in_another_currency(
    monkeypatch: pytest.MonkeyPatch, extra: dict[str, object]
) -> None:
    """A price in another or unknown currency is refused."""

    _set_response(monkeypatch, _chart([_result(126.5)[0] | extra]))

    with pytest.raises(QuoteUpdateError, match=r"'ABC' is in .*, not in GBP"):
        get_latest_quote("ABC", "GBP")


@pytest.mark.parametrize(
    "data",
    [
        _chart(None),
        _chart([]),
        _chart(_result()),
        _chart(_result(None)),
        _chart(_result(0)),
        _chart([{"meta": {}, "indicators": {"quote": [{}]}}]),
        _chart([{"timestamp": [_timestamp(1)], "indicators": {"quote": []}}]),
        {"finance": {"error": "Too many requests"}},
        [],
        None,
    ],
)
def test_get_latest_quote_without_price(
    monkeypatch: pytest.MonkeyPatch, data: object
) -> None:
    """QuoteUpdateError is expected by the form, which then shows the failed item."""

    _set_response(monkeypatch, data)

    with pytest.raises(QuoteUpdateError, match="'ABC'"):
        get_latest_quote("ABC")


@pytest.mark.parametrize(
    ("time_zone", "expected"),
    [
        ("Pacific/Auckland", date(2024, 1, 3)),
        ("UTC", date(2024, 1, 2)),
        ("America/New_York", date(2024, 1, 2)),
        (None, date(2024, 1, 2)),
        ("Mars/Olympus", date(2024, 1, 2)),
    ],
)
def test_date_of_quote_uses_time_zone_of_exchange(
    monkeypatch: pytest.MonkeyPatch, time_zone: str | None, expected: date
) -> None:
    """The date is the one at the exchange. The time zone from the settings is used only
    if the one of the exchange is missing or unknown."""

    monkeypatch.setattr(user_settings.settings, "_time_zone", ZoneInfo("Europe/Prague"))
    result = _result(1.5)[0]
    result["timestamp"] = [int(datetime(2024, 1, 2, 22, tzinfo=UTC).timestamp())]
    result["meta"] = {"exchangeTimezoneName": time_zone}
    _set_response(monkeypatch, _chart([result]))

    assert get_latest_quote("ABC")[0] == expected


def test_date_of_quote_does_not_use_time_zone_of_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A user in America gets the date of the exchange in London, not the day before."""

    monkeypatch.setattr(
        user_settings.settings, "_time_zone", ZoneInfo("America/Los_Angeles")
    )
    result = _result(1.5)[0]
    result["timestamp"] = [int(datetime(2024, 1, 2, 1, tzinfo=UTC).timestamp())]
    result["meta"] = {"exchangeTimezoneName": "Europe/London"}
    _set_response(monkeypatch, _chart([result]))

    assert get_latest_quote("ABC")[0] == date(2024, 1, 2)
