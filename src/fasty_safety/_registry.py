from collections.abc import Iterable
from typing import cast

from fastapi import FastAPI

from .design import Endpoint


def registered_design(app: FastAPI) -> tuple[type[Endpoint], ...] | None:
    return cast(
        tuple[type[Endpoint], ...] | None,
        getattr(app.state, "_fasty_safety_design", None),
    )


def remember_design(app: FastAPI, declarations: Iterable[type[Endpoint]]) -> None:
    app.state._fasty_safety_design = (*(registered_design(app) or ()), *declarations)
