"""Acceptance tests for spec 001: create and list in-memory tasks (AC-001.1 to AC-001.8)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from taskboard30_api.main import app


@pytest.fixture()
def store() -> Iterator[Any]:
    """A fresh, empty TaskStore wired into the app for one test."""
    from taskboard30_api.tasks import TaskStore, get_task_store

    fresh = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: fresh
    try:
        yield fresh
    finally:
        app.dependency_overrides.pop(get_task_store, None)


@pytest.fixture()
def tasks_client(store: Any) -> TestClient:
    return TestClient(app)


def _error_fields(response: Any) -> list[str]:
    return [str(entry["loc"][-1]) for entry in response.json()["detail"]]


def test_create_task_with_due_date(tasks_client: TestClient):  # AC-001.1
    response = tasks_client.post("/tasks", json={"title": "Buy milk", "due_date": "2026-12-24"})
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == "Buy milk"
    assert body["due_date"] == "2026-12-24"


def test_create_task_without_due_date(tasks_client: TestClient):  # AC-001.2
    response = tasks_client.post("/tasks", json={"title": "Call Bob"})
    assert response.status_code == 201
    assert response.json()["title"] == "Call Bob"
    assert response.json()["due_date"] is None


def test_create_task_with_null_due_date(tasks_client: TestClient):  # AC-001.2
    response = tasks_client.post("/tasks", json={"title": "Call Bob", "due_date": None})
    assert response.status_code == 201
    assert response.json()["due_date"] is None


def test_list_returns_tasks_in_creation_order(tasks_client: TestClient):  # AC-001.3
    created = [
        tasks_client.post("/tasks", json=payload).json()
        for payload in (
            {"title": "A", "due_date": "2026-01-01"},
            {"title": "B"},
            {"title": "C", "due_date": "2026-03-03"},
        )
    ]
    response = tasks_client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == created
    assert [task["title"] for task in response.json()] == ["A", "B", "C"]


def test_list_is_empty_without_tasks(tasks_client: TestClient):  # AC-001.4
    response = tasks_client.get("/tasks")
    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"title": None},
        {"title": 42},
        {"title": True},
        {"title": ["x"]},
        {"title": ""},
        {"title": "   "},
        {"title": "\t\n "},
        {"title": "x" * 201},
    ],
)
def test_invalid_title_is_rejected(tasks_client: TestClient, payload: dict):  # AC-001.5
    response = tasks_client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert "title" in _error_fields(response)
    assert tasks_client.get("/tasks").json() == []


def test_title_of_200_chars_is_accepted(tasks_client: TestClient):  # AC-001.5
    response = tasks_client.post("/tasks", json={"title": "x" * 200})
    assert response.status_code == 201
    assert response.json()["title"] == "x" * 200


@pytest.mark.parametrize(
    "due_date",
    [
        "24.12.2026",
        "2026-02-30",
        "2026-12-24T10:00:00",
        "2026-12-24T00:00:00",
        "2026-1-5",
        20261224,
    ],
)
def test_invalid_due_date_is_rejected(tasks_client: TestClient, due_date: Any):  # AC-001.6
    response = tasks_client.post("/tasks", json={"title": "Pay rent", "due_date": due_date})
    assert response.status_code == 422
    assert "due_date" in _error_fields(response)
    assert tasks_client.get("/tasks").json() == []


def test_restart_clears_tasks(store: Any):  # AC-001.7
    from taskboard30_api.tasks import TaskStore, get_task_store

    client = TestClient(app)
    assert client.post("/tasks", json={"title": "Before restart"}).status_code == 201
    assert len(client.get("/tasks").json()) == 1

    restarted = TaskStore()
    app.dependency_overrides[get_task_store] = lambda: restarted
    assert client.get("/tasks").json() == []


def test_task_limit_answers_507(tasks_client: TestClient):  # AC-001.8
    for index in range(1000):
        assert tasks_client.post("/tasks", json={"title": f"t{index}"}).status_code == 201
    response = tasks_client.post("/tasks", json={"title": "one too many"})
    assert response.status_code == 507
    assert response.json()["detail"] == "Task limit of 1000 reached"
    listed = tasks_client.get("/tasks").json()
    assert len(listed) == 1000
    assert all(task["title"] != "one too many" for task in listed)
