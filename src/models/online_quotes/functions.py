from datetime import date, datetime
from decimal import Decimal
from typing import Any

import requests
from src.models.user_settings import user_settings
from src.utilities.number_utils import get_decimal_exponent
lazy from requests.models import Response

# Yahoo Finance quotes have single precision, i.e. about 7 significant digits
SIGNIFICANT_DIGITS = 7
MIN_DECIMALS = 2


class QuoteUpdateError(ValueError):
    """Raised when an error occurs while updating quotes."""


def get_latest_quote(ticker_code: str) -> tuple[date, Decimal]:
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

    date_ = datetime.fromtimestamp(timestamp, tz=user_settings.settings.time_zone)
    return date_.date(), _convert_to_decimal(close)


def _convert_to_decimal(quote: float) -> Decimal:
    """Removes the noise of the conversion from single to double precision, for
    example 189.97000122070312 becomes 189.97."""

    decimal = Decimal(str(quote))
    decimals = max(SIGNIFICANT_DIGITS - 1 - decimal.adjusted(), MIN_DECIMALS)
    rounded = round(decimal, decimals).normalize()
    if get_decimal_exponent(rounded) < MIN_DECIMALS:
        return round(rounded, MIN_DECIMALS)
    return rounded
