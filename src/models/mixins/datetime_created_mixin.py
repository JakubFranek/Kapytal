from datetime import datetime

from src.models.user_settings import user_settings


class DatetimeCreatedMixin:
    __slots__ = ()
    _datetime_created: datetime

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._datetime_created = datetime.now(  # ty: ignore[missing-slot]
            user_settings.settings.time_zone
        ).replace(microsecond=0)

    @property
    def datetime_created(self) -> datetime:
        return self._datetime_created
