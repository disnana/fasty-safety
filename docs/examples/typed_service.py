from http import HTTPStatus
from typing import assert_type

from fastapi import FastAPI

from fasty_safety import (
    POST, AppData, AuditReport, Auth, Config, Endpoint, Ignore, Mode,
    Security, audit, inspect, register,
)
from docs.examples.typed_models import GreetingRequest, GreetingResponse


class Greeting(Endpoint, method=POST, path="/greetings"):
    auth = Auth.PUBLIC
    purpose = "Create a personalized greeting"
    status_code = HTTPStatus.CREATED


@Greeting.bind
def greet(body: GreetingRequest) -> GreetingResponse:
    return GreetingResponse(message=f"Hello, {body.name}.")


class LocalConfig(Config):
    mode = Mode.WARN
    require_response_model = True
    require_public_purpose = True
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
    assert_type(greet(body=GreetingRequest(name="FastAPI")), GreetingResponse)
    route, = inspect(service, route_key=("POST", "/greetings")).routes
    assert route.request_models == ("docs.examples.typed_models.GreetingRequest",)
    assert route.response_model == "docs.examples.typed_models.GreetingResponse"
    assert route.status_code == HTTPStatus.CREATED
    report = check_app(service)
    assert report.passed, report.summary()
    print(describe_app(service))
