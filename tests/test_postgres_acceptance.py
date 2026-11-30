"""Acceptance tests for spec 002: tasks persisted in Postgres (AC-002.1 to AC-002.3, AC-002.6)."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import Request
from fastapi.testclient import TestClient

from taskboard30_api.main import app

UNREACHABLE_URL = "postgresql://127.0.0.1:1/none"


@pytest.fixture()
def acceptance_database_url(request: pytest.FixtureRequest) -> str:
    """TEST_DATABASE_URL, else `postgres_url` once it exists, else an unreachable URL."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    try:
        return str(request.getfixturevalue("postgres_url"))
    except pytest.FixtureLookupError:
        return UNREACHABLE_URL


def _drop_tasks_table(url: str) -> None:
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")


@pytest.fixture()
def database_url(acceptance_database_url: str) -> Iterator[str]:
    yield acceptance_database_url
    app.dependency_overrides.clear()


def _new_store(url: str) -> Any:
    from taskboard30_api.tasks import PostgresTaskStore  # AC-002: behaviour missing until built

    return PostgresTaskStore(url)


def _use(store: Any) -> None:
    from taskboard30_api.tasks import get_task_store

    app.dependency_overrides[get_task_store] = lambda: store


def _fresh_database(url: str) -> Any:
    """Reset the table (after the store class is known to exist) and return a first store."""
    store = _new_store(url)
    _drop_tasks_table(url)
    return store


def test_tasks_survive_restart_and_second_instance(database_url: str):  # AC-002.1
    first = _fresh_database(database_url)
    _use(first)
    client = TestClient(app)
    created = [
        client.post("/tasks", json={"title": "A", "due_date": "2026-01-01"}).json(),
        client.post("/tasks", json={"title": "B"}).json(),
        client.post("/tasks", json={"title": "C", "due_date": "2026-03-03"}).json(),
    ]
    assert [task["title"] for task in created] == ["A", "B", "C"]

    for other in (_new_store(database_url), _new_store(database_url)):  # restart / second instance
        _use(other)
        response = TestClient(app).get("/tasks")
        assert response.status_code == 200
        assert response.json() == created


def test_post_stores_task_listed_last_by_any_instance(database_url: str):  # AC-002.2
    first = _fresh_database(database_url)
    second = _new_store(database_url)
    _use(first)
    client = TestClient(app)
    with_date = client.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert with_date.status_code == 201
    assert with_date.json()["title"] == "Buy milk"
    assert with_date.json()["due_date"] == "2026-12-24"

    _use(second)
    assert TestClient(app).get("/tasks").json() == [with_date.json()]
    without_date = TestClient(app).post("/tasks", json={"title": "Buy milk"})
    assert without_date.status_code == 201
    assert without_date.json()["due_date"] is None

    _use(first)
    listed = client.get("/tasks").json()
    assert listed == [with_date.json(), without_date.json()]


def test_unreachable_database_answers_503_and_recovers(database_url: str):  # AC-002.3
    good = _fresh_database(database_url)
    _use(good)
    client = TestClient(app)
    before = [client.post("/tasks", json={"title": f"before-{n}"}).json() for n in range(2)]

    _use(_new_store(UNREACHABLE_URL))
    down = TestClient(app, raise_server_exceptions=False)
    started = time.monotonic()
    post = down.post("/tasks", json={"title": "failed"})
    listing = down.get("/tasks")
    assert time.monotonic() - started < 5 * 2
    assert post.status_code == 503
    assert post.json() == {"detail": "Task storage is unavailable"}
    assert listing.status_code == 503
    assert listing.json() == {"detail": "Task storage is unavailable"}
    assert down.get("/health").status_code == 200
    assert down.get("/ready").status_code == 200

    _use(good)
    assert client.get("/tasks").json() == before


def test_unreachable_database_answers_within_five_seconds(database_url: str):  # AC-002.3
    _fresh_database(database_url)
    _use(_new_store(UNREACHABLE_URL))
    down = TestClient(app, raise_server_exceptions=False)
    for call in (
        lambda: down.post("/tasks", json={"title": "x"}),
        lambda: down.get("/tasks"),
    ):
        started = time.monotonic()
        response = call()
        assert time.monotonic() - started < 5
        assert response.status_code == 503


def test_non_answering_database_answers_503_within_five_seconds(database_url: str):  # AC-002.3
    _fresh_database(database_url)
    _use(_new_store("postgresql://10.255.255.1/none"))
    down = TestClient(app, raise_server_exceptions=False)
    for call in (
        lambda: down.post("/tasks", json={"title": "x"}),
        lambda: down.get("/tasks"),
    ):
        started = time.monotonic()
        response = call()
        assert time.monotonic() - started < 5
        assert response.status_code == 503
        assert response.json() == {"detail": "Task storage is unavailable"}


def test_limit_with_two_instances_racing_for_last_slot(database_url: str):  # AC-002.6
    first = _fresh_database(database_url)
    second = _new_store(database_url)
    first.list()  # creates the schema
    import psycopg

    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO tasks (id, title) SELECT gen_random_uuid(), 't' || n"
            " FROM generate_series(1, 999) n"
        )

    from taskboard30_api.tasks import get_task_store

    stores = {"first": first, "second": second}

    def pick_store(request: Request) -> Any:
        return stores[request.headers["x-instance"]]

    app.dependency_overrides[get_task_store] = pick_store
    barrier = threading.Barrier(2)
    results: list[Any] = []

    def post(instance: str, title: str) -> None:
        client = TestClient(app)
        barrier.wait()
        response = client.post("/tasks", json={"title": title}, headers={"X-Instance": instance})
        results.append((response.status_code, response.json()))

    threads = [
        threading.Thread(target=post, args=("first", "one")),
        threading.Thread(target=post, args=("second", "two")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    statuses = sorted(status for status, _ in results)
    assert statuses == [201, 507]
    rejected = next(body for status, body in results if status == 507)
    assert rejected == {"detail": "Task limit of 1000 reached"}

    listing = TestClient(app).get("/tasks", headers={"X-Instance": "second"})
    assert listing.status_code == 200
    assert len(listing.json()) == 1000
