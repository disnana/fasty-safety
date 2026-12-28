from typing import assert_type

from fastapi import FastAPI
from pydantic import BaseModel

from fasty_safety import (
    POST, AppData, AuditReport, Auth, Config, Endpoint, Ignore, Mode,
    Security, audit, inspect, register,
)


class GreetingRequest(BaseModel):
    name: str


class GreetingResponse(BaseModel):
    message: str


class Greeting(Endpoint, method=POST, path="/greetings"):
    auth = Auth.PUBLIC
    request = GreetingRequest
    response = GreetingResponse
    status_code = 201


@Greeting.bind
def greet(body: GreetingRequest) -> GreetingResponse:
    return GreetingResponse(message=f"Hello, {body.name}.")


class LocalConfig(Config):
    mode = Mode.WARN
    strict_ignores = True
    ignore = Ignore(Security.TRUSTED_HOST, reason="In-process example", location="middleware")


def build_app() -> FastAPI:
    app = FastAPI(openapi_url=None)
    register(app, Greeting)
    return app


def check_app(app: FastAPI) -> AuditReport:
    return audit(app, design=Greeting, config=LocalConfig)


def describe_app(app: FastAPI) -> AppData:
    data = inspect(app).to_dict()
    assert_type(data["routes"][0]["path"], str | None)
    return data


if __name__ == "__main__":
    service = build_app()
    assert_type(greet(GreetingRequest(name="FastAPI")), GreetingResponse)
    report = check_app(service)
    assert report.passed, report.summary()
    print(describe_app(service))
