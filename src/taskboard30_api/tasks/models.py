"""Request and response models for tasks."""

import re
from datetime import date
from typing import Any

from pydantic import BaseModel, Field, StrictStr, field_validator

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class TaskCreate(BaseModel):
    """Body of ``POST /tasks``; unknown fields are ignored."""

    title: StrictStr = Field(min_length=1, max_length=200)
    due_date: date | None = None

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        if value.strip() == "":
            raise ValueError("title must not be only whitespace")
        return value

    @field_validator("due_date", mode="before")
    @classmethod
    def _due_date_strict(cls, value: Any) -> Any:
        if value is None:
            return None
        if not isinstance(value, str) or not _DATE_RE.fullmatch(value):
            raise ValueError("due_date must be a string in the form YYYY-MM-DD")
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("due_date must be a real calendar date") from exc


class Task(BaseModel):
    """A stored task."""

    id: str
    title: str
    due_date: date | None
