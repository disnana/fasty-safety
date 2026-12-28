from typing import cast

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import GET, Auth, Endpoint, register


class Health(GET("/health")):  # type: ignore[misc]  # mypy rejects dynamically computed base classes.
    auth = Auth.PUBLIC
    purpose = "Service health"


def health() -> dict[str, str]:
    return {"status": "ok"}


cast(type[Endpoint], Health).bind(health)


class Ping(Endpoint):
    method = GET
    path = "/ping"
    auth = Auth.PUBLIC


@Ping.bind
def ping() -> dict[str, str]:
    return {"message": "pong"}


class Status(Endpoint, method=GET, path="/status"):
    auth = Auth.PUBLIC


@Status.bind
def status() -> dict[str, str]:
    return {"status": "ok"}


app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
register(app, [Health, Ping, Status])

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="localhost", port=8000)
