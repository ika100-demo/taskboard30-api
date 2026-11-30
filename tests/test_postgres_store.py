"""Unit tests of PostgresTaskStore against a real Postgres."""

from __future__ import annotations

import threading
import time
from datetime import date

import psycopg
import pytest

from taskboard30_api.tasks.models import TaskCreate
from taskboard30_api.tasks.postgres import PostgresTaskStore
from taskboard30_api.tasks.store import StorageUnavailableError, TaskLimitReachedError


def _create(title: str, due: date | None = None) -> TaskCreate:
    return TaskCreate.model_validate({"title": title, "due_date": due.isoformat() if due else None})


def test_order_and_visibility_across_instances(clean_database: str) -> None:
    first = PostgresTaskStore(clean_database)
    second = PostgresTaskStore(clean_database)
    first.add(_create("a"))
    second.add(_create("b"))
    first.add(_create("c"))
    assert [t.title for t in second.list()] == ["a", "b", "c"]
    assert PostgresTaskStore(clean_database).list() == first.list()


def test_due_date_round_trip(clean_database: str) -> None:
    store = PostgresTaskStore(clean_database)
    with_date = store.add(_create("x", date(2030, 1, 31)))
    without = store.add(_create("y"))
    assert with_date.due_date == date(2030, 1, 31)
    assert without.due_date is None
    assert store.list() == [with_date, without]


def test_limit_with_two_threads_racing(clean_database: str) -> None:
    limit = 3
    stores = [PostgresTaskStore(clean_database, limit), PostgresTaskStore(clean_database, limit)]
    for n in range(limit - 1):
        stores[0].add(_create(f"seed{n}"))
    results: list[str] = []
    barrier = threading.Barrier(2)

    def worker(store: PostgresTaskStore) -> None:
        barrier.wait()
        try:
            store.add(_create("race"))
            results.append("ok")
        except TaskLimitReachedError:
            results.append("full")

    threads = [threading.Thread(target=worker, args=(s,)) for s in stores]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == ["full", "ok"]
    assert len(stores[0].list()) == limit


def test_unset_dsn_raises() -> None:
    store = PostgresTaskStore("")
    with pytest.raises(StorageUnavailableError):
        store.list()
    with pytest.raises(StorageUnavailableError):
        store.add(_create("x"))


def test_refused_dsn_raises_quickly() -> None:
    store = PostgresTaskStore("postgresql://127.0.0.1:1/none")
    start = time.monotonic()
    with pytest.raises(StorageUnavailableError) as info:
        store.list()
    assert time.monotonic() - start < 5
    assert isinstance(info.value.__cause__, psycopg.OperationalError)


def test_schema_creation_is_idempotent(clean_database: str) -> None:
    PostgresTaskStore(clean_database).list()
    store = PostgresTaskStore(clean_database)
    store.add(_create("kept"))
    assert [t.title for t in PostgresTaskStore(clean_database).list()] == ["kept"]
