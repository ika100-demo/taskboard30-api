"""Unit tests for task models and the in-memory store."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from taskboard30_api.tasks import (
    TASK_LIMIT,
    TaskCreate,
    TaskLimitReachedError,
    TaskStore,
    get_task_store,
)


def test_add_keeps_creation_order() -> None:
    store = TaskStore()
    titles = ["a", "b", "c"]
    for t in titles:
        store.add(TaskCreate(title=t))
    assert [t.title for t in store.list()] == titles


def test_add_returns_task_with_uuid_and_due_date() -> None:
    task = TaskStore().add(TaskCreate(title="x", due_date="2026-12-24"))  # type: ignore[arg-type]
    assert len(task.id) == 36
    assert task.due_date == date(2026, 12, 24)


def test_list_returns_copy() -> None:
    store = TaskStore()
    store.add(TaskCreate(title="a"))
    store.list().clear()
    assert len(store.list()) == 1


def test_limit_reached() -> None:
    store = TaskStore(limit=2)
    store.add(TaskCreate(title="a"))
    store.add(TaskCreate(title="b"))
    with pytest.raises(TaskLimitReachedError):
        store.add(TaskCreate(title="c"))
    assert len(store.list()) == 2


def test_default_limit_and_singleton() -> None:
    assert TASK_LIMIT == 1000
    assert get_task_store() is get_task_store()


def test_title_boundaries_and_unchanged() -> None:
    assert TaskCreate(title="a" * 200).title == "a" * 200
    assert TaskCreate(title="  hi  ").title == "  hi  "
    with pytest.raises(ValidationError):
        TaskCreate(title="a" * 201)


@pytest.mark.parametrize("title", ["", "   ", "\t\n", 5, None, True, ["a"]])
def test_invalid_titles(title: Any) -> None:
    with pytest.raises(ValidationError):
        TaskCreate(title=title)


def test_due_date_valid_and_none() -> None:
    assert TaskCreate(title="a").due_date is None
    assert TaskCreate(title="a", due_date=None).due_date is None
    assert TaskCreate(title="a", due_date="2020-01-01").due_date == date(2020, 1, 1)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "value",
    [
        "2026-02-30",
        "2026-12-24T00:00:00",
        "2026-12-24T10:00:00",
        "24.12.2026",
        "2026-1-5",
        20261224,
        1767225600,
        True,
    ],
)
def test_invalid_due_dates(value: Any) -> None:
    with pytest.raises(ValidationError) as info:
        TaskCreate(title="a", due_date=value)
    assert info.value.errors()[0]["loc"] == ("due_date",)


def test_extra_fields_ignored() -> None:
    assert TaskCreate(title="a", other=1).title == "a"  # type: ignore[call-arg]
