"""Smoke tests for spec 001 (AC-001.1, AC-001.2, AC-001.3): only through SMOKE_BASE_URL."""

from __future__ import annotations

import uuid

import httpx
import pytest


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_with_due_date(smoke_base_url: str) -> None:  # AC-001.1
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(
        smoke_base_url + "/tasks", json={"title": title, "due_date": "2026-12-24"}, timeout=10
    )
    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], str)
    assert body["id"] != ""
    assert body["title"] == title
    assert body["due_date"] == "2026-12-24"


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_create_task_without_due_date(smoke_base_url: str) -> None:  # AC-001.2
    title = f"smoke-{uuid.uuid4()}"
    response = httpx.post(smoke_base_url + "/tasks", json={"title": title}, timeout=10)
    assert response.status_code == 201
    assert response.json()["title"] == title
    assert response.json()["due_date"] is None


@pytest.mark.smoke
@pytest.mark.writes
def test_smoke_list_keeps_creation_order(smoke_base_url: str) -> None:  # AC-001.3
    run = uuid.uuid4()
    created = [
        httpx.post(smoke_base_url + "/tasks", json={"title": f"smoke-{run}-{n}"}, timeout=10).json()
        for n in range(3)
    ]
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    mine = [task for task in response.json() if task["title"].startswith(f"smoke-{run}-")]
    assert mine == created


@pytest.mark.smoke
def test_smoke_list_tasks_read_only(smoke_base_url: str) -> None:  # AC-001.3
    response = httpx.get(smoke_base_url + "/tasks", timeout=10)
    assert response.status_code == 200
    tasks = response.json()
    assert isinstance(tasks, list)
    for task in tasks:
        assert set(task) == {"id", "title", "due_date"}
