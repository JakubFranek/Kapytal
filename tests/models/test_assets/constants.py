from datetime import datetime

from src.models.user_settings import user_settings

# Fixed limits make failures repeatable. They are far from the years 1 and 9999, where
# adding a day or converting to UTC can fail.
MIN_DATETIME = datetime(2000, 1, 1, tzinfo=user_settings.settings.time_zone)
MAX_DATETIME = datetime(2100, 1, 1, tzinfo=user_settings.settings.time_zone)

_DAY = datetime(2024, 1, 1, tzinfo=user_settings.settings.time_zone)
COMMON_DATETIMES = (
    _DAY,
    _DAY.replace(hour=12),
    _DAY.replace(hour=23, minute=59, second=59, microsecond=999_999),
    _DAY.replace(day=2),
)
