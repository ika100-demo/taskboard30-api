"""Acceptance tests for spec 002: 422 bodies with the contract's rule ids (AC-002.4, AC-002.5)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard30_api.main import app


@pytest.fixture()
def client() -> Iterator[TestClient]:
    from taskboard30_api.tasks import TaskStore, get_task_store

    fresh = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: fresh
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def _item(response: Any, rule: str) -> dict[str, Any] | None:
    assert response.status_code == 422
    for entry in response.json()["detail"]:
        if entry.get("type") == rule and entry.get("loc") == ["body", "title"]:
            return dict(entry)
    return None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": ""},
        {"title": "   "},
    ],
    ids=["missing", "null", "empty", "whitespace"],
)
def test_title_required_rule_id(client: TestClient, body: dict[str, Any]):  # AC-002.4
    response = client.post("/tasks", json=body)
    item = _item(response, "title-required")
    assert item is not None, response.json()
    assert item["msg"] == "Title is required"
    assert client.get("/tasks").json() == []


def test_title_too_long_rule_id(client: TestClient):  # AC-002.5
    response = client.post("/tasks", json={"title": "x" * 201})
    item = _item(response, "title-max")
    assert item is not None, response.json()
    assert item["msg"] == "Title can have at most 200 characters"
    assert client.get("/tasks").json() == []


def test_title_of_200_characters_stored_in_postgres(request: pytest.FixtureRequest):  # AC-002.5
    import os

    from taskboard30_api.tasks import PostgresTaskStore, get_task_store

    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        try:
            url = str(request.getfixturevalue("postgres_url"))
        except pytest.FixtureLookupError:
            url = "postgresql://127.0.0.1:1/none"
    store = PostgresTaskStore(url)
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    app.dependency_overrides[get_task_store] = lambda: store
    try:
        title = "x" * 200
        client = TestClient(app)
        response = client.post("/tasks", json={"title": title})
        assert response.status_code == 201
        assert [task["title"] for task in client.get("/tasks").json()] == [title]
    finally:
        app.dependency_overrides.pop(get_task_store, None)


def test_title_of_200_characters_accepted(client: TestClient):  # AC-002.5
    response = client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert len(client.get("/tasks").json()) == 1
