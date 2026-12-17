from abc import abstractmethod
from datetime import datetime

from src.models.user_settings import user_settings


class DatetimeCreatedMixin:
    __slots__ = ()

    def __init__(self, *args: object, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        self._datetime_created: datetime = datetime.now(
            user_settings.settings.time_zone
        ).replace(microsecond=0)

    @property
    def datetime_created(self) -> datetime:
        return self._datetime_created

    @property
    @abstractmethod
    def _datetime_created(self) -> datetime: ...

    @_datetime_created.setter
    @abstractmethod
    def _datetime_created(self, value: datetime) -> None: ...
