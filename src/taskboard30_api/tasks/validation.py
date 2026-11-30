"""422 bodies for ``POST /tasks`` that carry the contract's rule ids."""

from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

_TITLE_LOC = ("body", "title")
_DUE_DATE_LOC = ("body", "due_date")

_REQUIRED = "Title is required"
_MESSAGES = {
    "title-required": _REQUIRED,
    "title-min": _REQUIRED,
    "title-max": "Title can have at most 200 characters",
    "title-type": "Title must be text",
    "due-date-format": "Due date must be a date in the form YYYY-MM-DD",
}


def _title_types(error: Mapping[str, Any]) -> list[str]:
    kind = error.get("type")
    if kind == "string_too_short":
        return ["title-required", "title-min"]
    if kind == "string_too_long":
        return ["title-max"]
    if kind == "string_type":
        return ["title-required"] if error.get("input") is None else ["title-type"]
    if kind in ("missing", "value_error"):
        return ["title-required"]
    return []


def task_error_items(errors: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Map pydantic error items to ``{"loc", "type", "msg"}`` with rule ids."""
    items: list[dict[str, Any]] = []
    seen: set[tuple[tuple[Any, ...], str]] = set()

    def add(loc: Sequence[Any], kind: str, msg: str) -> None:
        key = (tuple(loc), kind)
        if key in seen:
            return
        seen.add(key)
        items.append({"loc": list(loc), "type": kind, "msg": msg})

    for error in errors:
        loc = tuple(error.get("loc", ()))
        if loc == _TITLE_LOC and (kinds := _title_types(error)):
            for kind in kinds:
                add(loc, kind, _MESSAGES[kind])
        elif loc == _DUE_DATE_LOC:
            add(loc, "due-date-format", _MESSAGES["due-date-format"])
        else:
            add(loc, str(error.get("type", "")), str(error.get("msg", "")))
    return items


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Answer 422 with rule-id items."""
    return JSONResponse(status_code=422, content={"detail": task_error_items(exc.errors())})
