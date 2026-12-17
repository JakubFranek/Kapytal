import json
from datetime import datetime
from typing import Any
lazy from collections.abc import Callable

from src.models.mixins.json_serializable_mixin import JSONSerializableMixin


class CustomJSONEncoder(json.JSONEncoder):
    def __init__(
        self,
        *,
        skipkeys: bool = False,
        ensure_ascii: bool = True,
        check_circular: bool = True,
        allow_nan: bool = True,
        sort_keys: bool = False,
        indent: int | str | None = None,
        separators: tuple[str, str] | None = None,
        default: Callable[..., Any] | None = None,
    ) -> None:
        """Arguments indent and separators are overriden!"""

        _indent = indent if indent is not None else 2
        _separators = separators if separators is not None else (", ", ": ")
        super().__init__(
            indent=_indent,
            separators=_separators,
            default=default,
            skipkeys=skipkeys,
            ensure_ascii=ensure_ascii,
            check_circular=check_circular,
            allow_nan=allow_nan,
            sort_keys=sort_keys,
        )

    def default(self, o: object) -> object:
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, JSONSerializableMixin):
            return o.serialize()
        return super().default(o)  # call to raise proper TypeError
