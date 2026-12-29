from datetime import datetime

from src.models.user_settings import user_settings

# Fixed limits make failures repeatable. They are far from the years 1 and 9999, where
# adding a day or converting to UTC can fail.
MIN_DATETIME = datetime(2000, 1, 1, tzinfo=user_settings.settings.time_zone)
MAX_DATETIME = datetime(2100, 1, 1, tzinfo=user_settings.settings.time_zone)
