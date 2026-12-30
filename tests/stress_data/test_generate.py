import json
from typing import Any

import pytest
from src.models.json.custom_json_decoder import CustomJSONDecoder
from src.models.json.custom_json_encoder import CustomJSONEncoder
from src.models.record_keeper import RecordKeeper
from tests.stress_data.generate import MIN_TRANSACTION_COUNT, StressDataGenerator


def _to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, cls=CustomJSONEncoder, ensure_ascii=False)


@pytest.mark.parametrize("transaction_count", [MIN_TRANSACTION_COUNT, 5_000])
def test_generated_data_are_valid(transaction_count: int) -> None:
    """The app must be able to load the generated data, and must save them in exactly
    the same form. Fails if the generator falls behind a change of the file format."""

    text = _to_json(StressDataGenerator(transaction_count).generate()["data"])
    data = json.loads(text, cls=CustomJSONDecoder)
    record_keeper = RecordKeeper.deserialize(data, lambda _: None)

    assert len(record_keeper.transactions) == transaction_count
    assert _to_json(record_keeper.serialize(lambda _: None)) == text


def test_generated_data_are_reproducible() -> None:
    """Measurements are comparable only if the same seed creates the same data."""

    first, second, other = (
        _to_json(StressDataGenerator(MIN_TRANSACTION_COUNT, seed).generate())
        for seed in (1, 1, 2)
    )
    assert first == second
    assert first != other
