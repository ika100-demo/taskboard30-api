"""Unit tests of the pydantic error to rule id mapping."""

from typing import Any

import pytest
from pydantic import ValidationError

from taskboard30_api.tasks.models import TaskCreate
from taskboard30_api.tasks.validation import task_error_items

LOC = ["body", "title"]


def _items(payload: dict[str, Any]) -> list[dict[str, Any]]:
    with pytest.raises(ValidationError) as info:
        TaskCreate.model_validate(payload)
    errors = [{**e, "loc": ("body", *e["loc"])} for e in info.value.errors()]
    return task_error_items(errors)


def _item(kind: str, msg: str) -> dict[str, Any]:
    return {"loc": LOC, "type": kind, "msg": msg}


REQUIRED = "Title is required"


@pytest.mark.parametrize("payload", [{}, {"title": None}, {"title": "   "}, {"title": "\t\n"}])
def test_required(payload: dict[str, Any]) -> None:
    assert _items(payload) == [_item("title-required", REQUIRED)]


def test_empty_title_gives_two_items() -> None:
    assert _items({"title": ""}) == [
        _item("title-required", REQUIRED),
        _item("title-min", REQUIRED),
    ]


def test_201_chars_is_too_long() -> None:
    assert _items({"title": "a" * 201}) == [
        _item("title-max", "Title can have at most 200 characters")
    ]


def test_200_chars_is_valid() -> None:
    assert TaskCreate.model_validate({"title": "a" * 200}).title == "a" * 200


@pytest.mark.parametrize("value", [5, True, ["a"], {"a": 1}])
def test_non_string_title(value: Any) -> None:
    assert _items({"title": value}) == [_item("title-type", "Title must be text")]


@pytest.mark.parametrize("value", ["2024-13-01", "tomorrow", 5, "2024-1-1"])
def test_due_date_format(value: Any) -> None:
    assert _items({"title": "x", "due_date": value}) == [
        {
            "loc": ["body", "due_date"],
            "type": "due-date-format",
            "msg": "Due date must be a date in the form YYYY-MM-DD",
        }
    ]


def test_other_errors_pass_through() -> None:
    errors = [{"loc": ("body",), "type": "model_attributes_type", "msg": "bad", "input": 1}]
    assert task_error_items(errors) == [
        {"loc": ["body"], "type": "model_attributes_type", "msg": "bad"}
    ]


def test_duplicates_collapse() -> None:
    err = {"loc": ("body", "title"), "type": "missing", "msg": "x"}
    assert task_error_items([err, err]) == [_item("title-required", REQUIRED)]
