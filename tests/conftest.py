"""Shared pytest fixtures."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from scripts.contract_pytest import Send
from taskboard30_api.main import app


@pytest.fixture()
def client() -> TestClient:
    """A TestClient for the FastAPI application."""
    return TestClient(app)


@pytest.fixture()
def contract_send() -> Iterator[Send]:
    """Contract sender against the app with a fresh in-memory store (no database needed)."""
    from taskboard30_api.tasks import TaskStore, get_task_store

    app.dependency_overrides[get_task_store] = TaskStore
    client = TestClient(app)

    def send(endpoint: str, body: dict[str, Any]) -> tuple[int, Any]:
        method, path = endpoint.split(" ", 1)
        if "{" in path:
            raise AssertionError(
                f"{endpoint} has a path parameter: extend contract_send in tests/conftest.py"
            )
        response = client.request(method, path, json=body)
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, response.text

    try:
        yield send
    finally:
        app.dependency_overrides.pop(get_task_store, None)


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """TEST_DATABASE_URL, else a throwaway postgres container."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine", driver=None) as container:
        yield container.get_connection_url()


@pytest.fixture()
def clean_database(postgres_url: str) -> str:
    """Drop the tasks table so each test starts empty and exercises schema creation."""
    import psycopg

    with psycopg.connect(postgres_url, autocommit=True) as conn:
        conn.execute("DROP TABLE IF EXISTS tasks")
    return postgres_url
