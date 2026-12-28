from collections.abc import Iterable
from os import PathLike
from pathlib import Path
import re

from fastapi import FastAPI
from fastapi.routing import APIRoute

from .design import _METHODS
from .inspection import DependencyInfo, inspect


def _dependency_notes(
    dependencies: tuple[DependencyInfo, ...], *, depth: int = 0,
) -> Iterable[str]:
    for dependency in dependencies:
        yield (
            f"{'  ' * depth}{dependency.callable!r} "
            f"(use_cache={dependency.use_cache!r}, scope={dependency.scope!r}, "
            f"security_scopes={dependency.security_scopes!r})"
        )
        yield from _dependency_notes(dependency.dependencies, depth=depth + 1)


def export_design(app: FastAPI, *, output: str | PathLike[str] | None = None) -> str:
    """Generate an importable Python draft, optionally writing a new file."""
    lines = [
        "# Generated draft from registered FastAPI routes.",
        "# Review authentication, authorization and purpose before using this design.",
        "# Observed references are comments to keep the design independent of the app.",
        "from fasty_safety import Auth, Endpoint",
    ]
    keys: set[tuple[str, str]] = set()
    names: set[str] = set()
    for route, registered in zip(inspect(app).routes, app.routes, strict=True):
        if route.kind == "builtin":
            continue
        if not isinstance(registered, APIRoute) or route.path is None:
            lines.extend(("", f"# Skipped {route.kind!r} at {route.path!r}."))
            continue
        for method in route.methods:
            if method not in _METHODS:
                lines.extend(("", f"# Unsupported method {method!r} at {route.path!r}."))
                continue
            key = (method, route.path)
            if key in keys:
                lines.extend(("", f"# Duplicate route {method!r} at {route.path!r}; review route order."))
                continue
            keys.add(key)
            parts = re.findall(r"[A-Za-z0-9]+", route.path)
            base = method.title() + ("".join(part.title() for part in parts) or "Root")
            name, suffix = base, 2
            while name in names:
                name = f"{base}{suffix}"
                suffix += 1
            names.add(name)
            lines.extend((
                "", "", f"class {name}(Endpoint, method={method!r}, path={route.path!r}):",
                "    auth = Auth.UNDEFINED",
            ))
            if route.status_code is not None:
                lines.append(f"    status_code = {route.status_code!r}")
            if route.deprecated:
                lines.append("    deprecated = True")
            if route.handler is not None:
                lines.append(f"    # Observed handler: {route.handler!r}")
            if route.request_models:
                lines.append(f"    # Observed request models: {route.request_models!r}")
            if route.response_model is not None:
                lines.append(f"    # Observed response model: {route.response_model!r}")
            if route.dependencies:
                lines.append("    # Observed dependency graph:")
                lines.extend(f"    #   {note}" for note in _dependency_notes(route.dependencies))

    source = "\n".join(lines) + "\n"
    if output is not None:
        with Path(output).open("x", encoding="utf-8", newline="\n") as file:
            file.write(source)
    return source
