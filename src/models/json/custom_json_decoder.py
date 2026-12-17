import json
from typing import Any
lazy from collections.abc import Callable

from src.models.model_objects.currency_objects import Currency
from src.models.user_settings.user_settings_class import UserSettings

type DecodedObject = Currency | UserSettings | dict[str, object]


class CustomJSONDecoder(json.JSONDecoder):
    def __init__(
        self,
        *,
        parse_float: Callable[[str], Any] | None = None,
        parse_int: Callable[[str], Any] | None = None,
        parse_constant: Callable[[str], Any] | None = None,
        strict: bool = True,
        object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] | None = None,
        array_hook: Callable[[list[Any]], Any] | None = None,
    ) -> None:
        super().__init__(
            object_hook=self._object_hook,
            parse_float=parse_float,
            parse_int=parse_int,
            parse_constant=parse_constant,
            strict=strict,
            object_pairs_hook=object_pairs_hook,
            array_hook=array_hook,
        )

    @staticmethod
    def _object_hook(obj: dict[str, Any]) -> DecodedObject:
        if "datatype" in obj:
            match obj["datatype"]:
                case "Currency":
                    return Currency.deserialize(data=obj)
                case "UserSettings":
                    return UserSettings.deserialize(data=obj)
                case _:
                    return obj
        if "data" in obj:
            return obj
        raise NotImplementedError
