from contextlib import asynccontextmanager
from typing import Annotated

import pytest
from fastapi import APIRouter, FastAPI, HTTPException, Request, WebSocket
from fastapi import Security as DependsWithScopes
from fastapi.security import SecurityScopes
from fastapi.testclient import TestClient

from fasty_safety import GET, Auth, Config, Endpoint, Security, audit, inspect, protect, register


def test_nested_router_preserves_prefix_and_inherited_dependencies():
    def global_check() -> None:
        pass

    def router_check() -> None:
        pass

    app = FastAPI(dependencies=[DependsWithScopes(global_check)])
    outer = APIRouter(dependencies=[DependsWithScopes(router_check)])
    inner = APIRouter()

    @inner.get("/{item_id}")
    def item(item_id: int) -> int:
        return item_id

    outer.include_router(inner, prefix="/items")
    app.include_router(outer, prefix="/api")
    path = "/api/items/{item_id}"
    route, = inspect(app, route_key=("GET", path)).routes
    assert route.path_parameters == ("item_id",)
    assert [d.callable.split(".")[-1] for d in route.dependencies] == [
        "global_check", "router_check",
    ]
    assert any(r.path == "/{item_id}" for r in inner.routes)
    with TestClient(app) as client:
        assert client.get("/api/items/42").json() == 42


def test_an_earlier_prefixed_router_cannot_shadow_a_declared_route():
    router = APIRouter(prefix="/records")

    @router.get("/{record_id:int}")
    def by_id(record_id: int) -> int:
        return record_id

    def authenticate() -> None:
        raise HTTPException(401)

    class Record(Endpoint, method=GET, path="/records/{name}"):
        auth = Auth.REQUIRED
        dependencies = authenticate

    @Record.bind
    def by_name(name: str) -> str:
        return name

    app = FastAPI()
    app.include_router(router)
    with pytest.raises(ValueError, match="conflicts with earlier route"):
        register(app, Record)
    assert all(getattr(route, "path", None) != Record.path for route in app.routes)

    app.get(Record.path, dependencies=[DependsWithScopes(authenticate)])(by_name)
    findings = audit(app, design=Record).findings
    assert any(item.rule is Security.AMBIGUOUS_ROUTE and item.location == f"GET {Record.path}"
               for item in findings)


def test_static_routes_and_websockets_coexist_with_general_http_routes():
    app = FastAPI()

    @app.get("/records/me")
    def my_record() -> str:
        return "self"

    @app.websocket("/records/{name}")
    async def record_socket(socket: WebSocket, name: str) -> None:
        await socket.accept()
        await socket.send_text(name)

    class Record(Endpoint, method=GET, path="/records/{name}"):
        auth = Auth.PUBLIC

    @Record.bind
    def record(name: str) -> str:
        return name

    register(app, Record)
    assert all(item.rule is not Security.AMBIGUOUS_ROUTE for item in audit(app).findings)
    with TestClient(app) as client:
        assert client.get("/records/me").json() == "self"
        assert client.get("/records/alice").json() == "alice"
        with client.websocket_connect("/records/alice") as socket:
            assert socket.receive_text() == "alice"


def test_route_index_preserves_first_match_and_is_rebuilt_for_each_audit():
    app = FastAPI(openapi_url=None)
    app.post("/records/me")(lambda: {})
    app.get("/records/{name}")(lambda name: {})
    app.get("/records/me")(lambda: {})
    app.get("/records/me")(lambda: {})

    def conflicts():
        return [item.evidence for item in audit(app, language="en").findings
                if item.rule is Security.AMBIGUOUS_ROUTE]

    assert conflicts() == ["Earlier registered route: /records/{name}."] * 2
    app.router.routes.pop(1)
    assert conflicts() == ["Earlier registered route: /records/me."]


def test_an_earlier_mount_cannot_take_a_registered_http_path():
    app = FastAPI()
    app.mount("/mounted", FastAPI())

    class Resource(Endpoint, method=GET, path="/mounted/{key:int}"):
        auth = Auth.PUBLIC

    @Resource.bind
    def resource(key: int) -> int:
        return key

    with pytest.raises(ValueError, match="conflicts with earlier route /mounted"):
        register(app, Resource)


def test_router_lifespan_state_is_preserved_by_startup_audit():
    events = []

    @asynccontextmanager
    async def router_lifespan(app):
        events.append("enter")
        yield {"source": "router"}
        events.append("exit")

    router = APIRouter(lifespan=router_lifespan)
    app = FastAPI()
    app.include_router(router)

    class Root(Endpoint, method=GET, path="/"):
        auth = Auth.PUBLIC

    @Root.bind
    def root(request: Request) -> str:
        return request.state.source

    class TestConfig(Config):
        ignore = (Security.DOCS, Security.REDOC, Security.OPENAPI, Security.TRUSTED_HOST)

    register(app, Root)
    protect(app, config=TestConfig)
    with TestClient(app) as client:
        assert client.get("/").json() == "router"
    assert events == ["enter", "exit"]


def test_security_scopes_are_forwarded_and_checked():
    def authorize(scopes: SecurityScopes) -> list[str]:
        return scopes.scopes

    access = DependsWithScopes(authorize, scopes=["read"])

    class Records(Endpoint, method=GET, path="/records"):
        auth = Auth.REQUIRED
        dependencies = access

    @Records.bind
    def records(scopes: Annotated[list[str], access]) -> list[str]:
        return scopes

    app = FastAPI()
    register(app, Records)
    assert not any(item.rule is Security.MISSING_DEPENDENCY for item in audit(app).findings)
    with TestClient(app) as client:
        assert client.get("/records").json() == ["read"]

    old_app = FastAPI()
    old_app.get("/records", dependencies=[DependsWithScopes(authorize, scopes=["other"])])(lambda: [])
    assert any(item.rule is Security.MISSING_DEPENDENCY for item in audit(old_app, design=Records).findings)
