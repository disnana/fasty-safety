"""Run with the same interpreter and dependencies, changing only fasty-safety."""

import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from fastapi import FastAPI
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import GET, Auth, Endpoint, audit, export_design, register
from fasty_safety._audit_target import audit_target


class Response(BaseModel):
    name: str
    revision: int


def handler() -> Response:
    return Response(name="example", revision=1)


def build(count):
    service = FastAPI(openapi_url=None)
    service.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
    register(service, [
        type(f"Route{i}", (Endpoint,), {
            "method": GET, "path": f"/items/{i}", "auth": Auth.PUBLIC, "handler": staticmethod(handler),
        }) for i in range(count)
    ])
    return service


def measure(fn):
    fn()
    samples = []
    for _ in range(7):
        start = perf_counter()
        fn()
        samples.append(perf_counter() - start)
    return round(median(samples) * 1000, 2)


if __name__ == "__main__":
    app = build(1000)
    assert audit(app).passed
    with TemporaryDirectory() as folder:
        path = Path(folder) / "review.json"
        design = export_design(app, format="json", output=path, include_audit=False)

        def summary():
            result = audit_target("__main__:app", baseline=path, include_route_index=True)
            assert result.passed
            return json.dumps(result.summary_data(), separators=(",", ":"))

        print(json.dumps({
            "audit_ms": measure(lambda: audit(app)),
            "baseline_summary_ms": measure(summary),
            "summary_bytes": len(summary().encode()),
            "export_bytes": len(design.encode()),
        }))
