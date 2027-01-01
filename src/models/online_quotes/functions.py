from datetime import date, datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import requests
from src.models.user_settings import user_settings
from src.utilities.number_utils import get_decimal_exponent
lazy from requests.models import Response

# Yahoo Finance quotes have single precision, i.e. about 7 significant digits
SIGNIFICANT_DIGITS = 7
MIN_DECIMALS = 2

# Some exchanges quote in a hundredth of the currency, such as pence in London
MINOR_UNITS = {"GBp": "GBP", "ZAc": "ZAR", "ILA": "ILS"}


class QuoteUpdateError(ValueError):
    """Raised when an error occurs while updating quotes."""


def get_latest_quote(
    ticker_code: str, currency_code: str | None = None
) -> tuple[date, Decimal]:
    """Raises QuoteUpdateError if there is no quote, or if a currency is expected and
    the quote is in another one."""

    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker_code}"
    params: dict[str, str] = {"interval": "1d", "range": "1d"}
    response: Response = requests.get(
        url, headers={"User-Agent": "Mozilla/5.0"}, params=params, timeout=10
    )
    response.raise_for_status()

    data: Any = response.json()
    try:
        result = data["chart"]["result"][0]
        closes = result["indicators"]["quote"][0]["close"]
        # the price can be null, for example if there has been no trade yet
        timestamp, close = next(
            (timestamp, close)
            for timestamp, close in zip(
                reversed(result["timestamp"]), reversed(closes), strict=True
            )
            if close is not None and close > 0
        )
    except (KeyError, IndexError, TypeError, ValueError, StopIteration) as exception:
        raise QuoteUpdateError(
            f"No data found for ticker '{ticker_code}'."
        ) from exception

    meta = result.get("meta") or {}
    date_ = datetime.fromtimestamp(timestamp, tz=_get_time_zone(meta))
    quote = _convert_to_decimal(close)
    quoted_in = meta.get("currency")
    if quoted_in in MINOR_UNITS:
        quoted_in = MINOR_UNITS[quoted_in]
        quote /= 100
    if currency_code is not None and quoted_in != currency_code:
        raise QuoteUpdateError(
            f"The quote for ticker '{ticker_code}' is in "
            f"{quoted_in or 'an unknown currency'}, not in {currency_code}."
        )
    return date_.date(), quote


def _get_time_zone(meta: dict[str, Any]) -> ZoneInfo:
    """Returns the time zone of the exchange, or the one from the settings if the
    exchange has none or an unknown one."""

    try:
        return ZoneInfo(meta["exchangeTimezoneName"])
    except KeyError, TypeError, ValueError:
        return user_settings.settings.time_zone


def _convert_to_decimal(quote: float) -> Decimal:
    """Removes the noise of the conversion from single to double precision, for
    example 189.97000122070312 becomes 189.97."""

    decimal = Decimal(str(quote))
    decimals = max(SIGNIFICANT_DIGITS - 1 - decimal.adjusted(), MIN_DECIMALS)
    rounded = round(decimal, decimals).normalize()
    if get_decimal_exponent(rounded) < MIN_DECIMALS:
        return round(rounded, MIN_DECIMALS)
    return rounded
