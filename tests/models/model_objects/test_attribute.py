from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.models.mixins.name_mixin import NameLengthError
from src.models.model_objects.attributes import Attribute, AttributeType
from tests.models.test_assets.composites import (
    attribute_names,
    attributes,
    everything_except,
    names,
)


@given(name=attribute_names(), type_=st.sampled_from(AttributeType))
def test_creation(name: str, type_: AttributeType) -> None:
    attribute = Attribute(name, type_)

    assert attribute.name == name
    assert attribute.__str__() == name
    assert attribute.__repr__() == f"Attribute('{name}', {type_.name})"


def test_rename_keeps_identity() -> None:
    """Sets still find a renamed attribute; same names are not equality."""

    attribute = Attribute("Old", AttributeType.TAG)
    attributes_ = frozenset((attribute,))
    attribute.name = "New"
    assert attribute in attributes_
    assert attribute != Attribute("New", AttributeType.TAG)


@given(
    name=everything_except(str),
    type_=st.sampled_from(AttributeType),
)
def test_name_invalid_type(name: Any, type_: AttributeType) -> None:
    with pytest.raises(TypeError, match=r"Attribute.name must be a string."):
        Attribute(name, type_)


@pytest.mark.parametrize("name", ["Total", "total", "TOTAL"])
@pytest.mark.parametrize("type_", AttributeType)
def test_name_invalid_value(name: str, type_: AttributeType) -> None:
    with pytest.raises(ValueError, match=r"The word 'Total' is reserved for Reports."):
        Attribute(name, type_)


@given(
    name=st.just(""),
    type_=st.sampled_from(AttributeType),
)
def test_name_too_short(name: str, type_: AttributeType) -> None:
    with pytest.raises(NameLengthError):
        Attribute(name, type_)


@given(
    name=names(min_size=65),
    type_=st.sampled_from(AttributeType),
)
def test_name_too_long(name: str, type_: AttributeType) -> None:
    with pytest.raises(NameLengthError):
        Attribute(name, type_)


@given(
    name=st.just("Valid Name"),
    type_=everything_except(AttributeType),
)
def test_type_invalid_type(name: str, type_: Any) -> None:
    with pytest.raises(TypeError, match=r"Attribute.type_ must be an AttributeType."):
        Attribute(name, type_)


@given(attr=attributes(None), other=everything_except(Attribute))
def test_eq_invalid_type(attr: Attribute, other: Any) -> None:
    result = attr.__eq__(other)
    assert result is NotImplemented
