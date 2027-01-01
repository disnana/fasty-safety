"""Source coordinates for already imported application objects."""

from functools import partial
import inspect
from pathlib import Path
from types import FunctionType, MethodType
from typing import TypedDict


class SourceLocation(TypedDict):
    file: str
    line: int


def source_location(value: object, root: Path) -> SourceLocation | None:
    """Locate a definition inside the project, including callable dependencies."""
    while isinstance(value, partial):
        value = value.func
    if isinstance(value, MethodType):
        value = value.__func__
    if not isinstance(value, (FunctionType, type)):
        value = getattr(type(value), "__call__", None) if callable(value) else None
    filename: str | None
    try:
        if isinstance(value, FunctionType):
            filename = value.__code__.co_filename
        elif isinstance(value, type):
            filename = inspect.getsourcefile(value)
        else:
            return None
        if filename is None or filename.startswith("<"):
            return None
        relative = Path(filename).resolve(strict=True).relative_to(root)
        if {"site-packages", "dist-packages"}.intersection(part.casefold() for part in relative.parts):
            return None
        if isinstance(value, FunctionType):
            line = value.__code__.co_firstlineno
        else:
            _, index = inspect.findsource(value)
            line = index + 1
    except (OSError, RuntimeError, SyntaxError, TypeError, ValueError):
        return None
    return {"file": relative.as_posix(), "line": line}
