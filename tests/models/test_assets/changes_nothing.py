from contextlib import contextmanager
lazy from collections.abc import Generator

lazy from src.models.record_keeper import RecordKeeper


@contextmanager
def changes_nothing(record_keeper: RecordKeeper) -> Generator[None]:
    """Checks that everything which would be saved is the same as before."""

    previous_data = record_keeper.serialize(lambda _: None)
    yield
    assert record_keeper.serialize(lambda _: None) == previous_data
