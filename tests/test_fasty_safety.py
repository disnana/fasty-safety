from collections.abc import Iterator
from contextlib import asynccontextmanager
import json
from types import ModuleType
from typing import Annotated

import pytest
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from fasty_safety import (
    GET, POST, AuditError, Auth, Authorization, Config, Endpoint, Ignore, Mode, Security,
    Language, SecurityWarning, audit, export_design, inspect, protect, register,
)
from fasty_safety import _i18n
from fasty_safety.cli import main


def quiet_app(**kwargs):
    app = FastAPI(openapi_url=None, **kwargs)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
    return app


def test_inspects_nested_dependencies_and_basic_settings():
    def common():
        return None

    def route_dep(_value=Depends(common)):
        return None

    app = FastAPI(debug=True, dependencies=[Depends(common)])
    app.add_middleware(CORSMiddleware, allow_origins=["*"])
    router = APIRouter(prefix="/v1")

    @router.get("/items/{item}", dependencies=[Depends(route_dep)])
    def items(item: str):
        return item

    app.include_router(router)
    app.mount("/external", FastAPI())
    info = inspect(app)
    route = next(route for route in info.routes if route.path == "/v1/items/{item}")
    assert route.path_parameters == ("item",)
    assert route.dependencies[1].dependencies[0].callable.endswith(".common")
    assert any(route.kind == "Mount" for route in info.routes)
    assert json.loads(json.dumps(info.to_dict()))["debug"]
    assert {finding.rule for finding in audit(app).findings} == {
        Security.DOCS, Security.REDOC, Security.OPENAPI, Security.DEBUG, Security.CORS,
        Security.TRUSTED_HOST, Security.AUTH_UNDEFINED, Security.UNSUPPORTED_ROUTE,
    }


def test_compares_design_to_existing_routes_and_reports_missing_requirements():
    class Body(BaseModel):
        name: str

    def authenticate():
        pass

    class Edit(Endpoint):
        method = POST
        path = "/items/{item}"
        auth = Auth.REQUIRED
        dependencies = authenticate
        request = Body
        status_code = 201

    class Missing(Endpoint):
        method = GET
        path = "/missing"
        auth = Auth.PUBLIC

    app = quiet_app()
    app.post(Edit.path)(lambda: {})
    app.get("/extra")(lambda: {})
    report = audit(app, design=[Edit, Missing])
    assert not report.passed
    assert [finding.rule for finding in report.findings].count(Security.CONTRACT_MISMATCH) == 3
    assert {finding.rule for finding in report.findings} == {
        Security.CONTRACT_MISMATCH, Security.MISSING_DEPENDENCY,
        Security.UNDESIGNED_ROUTE, Security.MISSING_ROUTE,
    }


def test_register_preserves_dependencies_yield_cache_and_overrides():
    events = []

    def authenticate(token: Annotated[str | None, Header()] = None) -> Iterator[str]:
        if token != "test-token":
            raise HTTPException(401)
        events.append("enter")
        yield "signed-in"
        events.append("exit")

    def authorize(user: Annotated[str, Depends(authenticate)]):
        if user != "signed-in":
            raise HTTPException(403)

    class Private(Endpoint):
        auth = Auth.REQUIRED
        dependencies = authenticate

    class Profile(Private, method=GET, path="/profile"):
        checks = authorize

    @Profile.bind
    async def profile(user: Annotated[str, Depends(authenticate)]):
        return {"user": user}

    for app in (quiet_app(), quiet_app()):
        register(app, [Private, Profile])
        assert audit(app, design=[Profile]).passed
        assert [route.endpoint for route in app.routes] == [profile]
        with TestClient(app) as client:
            assert client.get("/profile").status_code == 401
            assert client.get("/profile", headers={"token": "test-token"}).json() == {"user": "signed-in"}
            app.dependency_overrides[authenticate] = lambda: "other"
            assert client.get("/profile").status_code == 403
    assert events == ["enter", "exit", "enter", "exit"]


def test_bound_authorization_dependencies_inherit_without_loosening():
    def authenticate(role: Annotated[str | None, Header()] = None) -> str:
        if role is None:
            raise HTTPException(401)
        return role

    def admin_only(role: Annotated[str, Depends(authenticate)]):
        if role != "admin":
            raise HTTPException(403)

    def paid_only(plan: Annotated[str | None, Header()] = None):
        if plan != "paid":
            raise HTTPException(403)

    class Admin(Endpoint):
        auth = Auth.REQUIRED
        dependencies = authenticate
        roles = "admin"
        authorization = Authorization(roles=admin_only)

    class Export(Admin, method=GET, path="/export"):
        roles = ()
        plans = "paid"
        authorization = Authorization(plans=paid_only)

    app = quiet_app()
    Export.bind(lambda: {"ok": True})
    register(app, Export)
    assert audit(app, design=Export).passed
    with TestClient(app) as client:
        assert client.get("/export").status_code == 401
        assert client.get("/export", headers={"role": "user", "plan": "paid"}).status_code == 403
        assert client.get("/export", headers={"role": "admin"}).status_code == 403
        assert client.get("/export", headers={"role": "admin", "plan": "paid"}).status_code == 200

    existing = quiet_app()
    existing.get("/export", dependencies=[Depends(authenticate)])(lambda: {})
    findings = audit(existing, design=Export, language="en").findings
    assert [finding.rule for finding in findings] == [Security.MISSING_DEPENDENCY] * 2
    assert "admin_only" in findings[0].message
    assert "paid_only" in findings[1].message

    class Unbound(Admin, method=GET, path="/unbound"):
        roles = "user"

    with pytest.raises(ValueError, match="authorization binding"):
        register(app, Unbound)


def test_route_keywords_and_class_attributes_have_the_same_contract():
    class Short(Endpoint, method=GET, path="/short"):
        auth = Auth.PUBLIC

    class Long(Endpoint):
        method = GET
        path = "/long"
        auth = Auth.PUBLIC

    app = quiet_app()
    for endpoint in (Short, Long):
        endpoint.bind(lambda: {"ok": True})
        register(app, endpoint)

    assert audit(app, design=[Short, Long]).passed
    with pytest.raises(TypeError, match="declare method once"):
        class Repeated(Endpoint, method=GET, path="/repeated"):
            method = POST


def test_callable_http_method_inherits_auth_and_keeps_route_local():
    def authenticate(token: Annotated[str | None, Header()] = None):
        if token != "test-token":
            raise HTTPException(401)

    class Private(Endpoint):
        auth = Auth.REQUIRED
        dependencies = authenticate

    class Profile(GET("/profile"), Private):
        pass

    class Child(Profile):
        pass

    assert GET == "GET"
    Profile.bind(lambda: {"ok": True})
    app = quiet_app()
    register(app, [Private, Profile, Child])
    assert audit(app, design=[Profile, Child]).passed
    with TestClient(app) as client:
        assert client.get("/profile").status_code == 401
        assert client.get("/profile", headers={"token": "test-token"}).status_code == 200

    with pytest.raises(TypeError, match="declare path once"):
        class Duplicate(GET("/first")):
            path = "/second"


def test_registers_and_inspects_a_typed_request_and_response():
    class Body(BaseModel):
        name: str

    class Echo(Endpoint, method=POST, path="/echo"):
        auth = Auth.PUBLIC
        request = Body
        response = Body
        status_code = 201

    @Echo.bind
    def echo(body: Body) -> Body:
        return body

    app = quiet_app()
    register(app, Echo)
    assert audit(app, design=Echo).passed
    route = inspect(app).routes[0]
    assert route.request_models == (route.response_model,)
    assert route.request_models[0].endswith(".Body")
    with TestClient(app) as client:
        response = client.post("/echo", json={"name": "fasty-safety"})
        assert response.status_code == 201
        assert response.json() == {"name": "fasty-safety"}


def test_registration_is_atomic_and_invalidates_cached_openapi():
    class First(Endpoint):
        method = GET
        path = "/first"
        auth = Auth.PUBLIC
        handler = staticmethod(lambda: {})

    class Second(Endpoint):
        method = GET
        path = "/second"
        auth = Auth.REQUIRED
        roles = "admin"
        handler = staticmethod(lambda: {})

    app = FastAPI()
    original = app.openapi()
    with pytest.raises(ValueError, match="roles"):
        register(app, [First, Second])
    assert app.openapi() is original
    assert not any(route.path == "/first" for route in app.routes)
    register(app, First)
    assert "/first" in app.openapi()["paths"]
    with pytest.raises(ValueError, match="conflicts"):
        register(app, First)


def test_register_refuses_undefined_auth_and_inherited_auth_downgrade():
    class Undeclared(Endpoint):
        method = GET
        path = "/undeclared"

    class Private(Endpoint):
        auth = Auth.REQUIRED

    class Downgraded(Private):
        method = GET
        path = "/downgraded"
        auth = Auth.PUBLIC

    for endpoint in (Undeclared, Downgraded):
        with pytest.raises(ValueError, match="declare authentication"):
            register(quiet_app(), endpoint)


def test_protect_preserves_lifespan_state_teardown_and_modes():
    events = []

    @asynccontextmanager
    async def lifespan(app):
        events.append("startup")
        try:
            yield {"value": 42}
        finally:
            events.append("shutdown")

    class Strict(Config):
        mode = Mode.STRICT
        ignore = Ignore(Security.AUTH_UNDEFINED, reason="Test route")

    app = quiet_app(lifespan=lifespan)

    @app.get("/")
    def read_state(request: Request):
        return {"value": request.state.value}

    protect(app, config=Strict)
    with TestClient(app) as client:
        assert client.get("/").json() == {"value": 42}

    failing = quiet_app(lifespan=lifespan, debug=True)
    protect(failing, config=Strict)
    with pytest.raises(AuditError, match="SEC004"), TestClient(failing):
        pytest.fail("STRICT allowed startup")
    assert events == ["startup", "shutdown", "startup", "shutdown"]

    warning = quiet_app(debug=True)
    protect(warning)
    with pytest.warns(SecurityWarning, match="SEC004"), TestClient(warning):
        pass

    class Off(Config):
        mode = Mode.OFF

    off = quiet_app(debug=True)
    original = off.router.lifespan_context
    protect(off, config=Off)
    assert off.router.lifespan_context is original
    assert not audit(off, config=Off).passed


def test_audit_language_follows_os_and_can_be_overridden(monkeypatch):
    monkeypatch.setattr(_i18n, "_system_language", lambda: Language.JA)
    app = quiet_app(debug=True)
    japanese = audit(app)
    assert japanese.language is Language.JA
    assert "デバッグモードが有効です。" in japanese.summary()
    assert "推奨対応" in japanese.summary()
    assert japanese.to_dict()["findings"][0]["rule"] is Security.DEBUG
    assert japanese.to_dict()["findings"][0]["certainty"] == "observed"

    class English(Config):
        language = "en"

    assert "Debug mode is enabled." in audit(app, config=English).summary()
    assert "デバッグモードが有効です。" in audit(app, config=English, language="ja").summary()

    protect(app)
    with pytest.warns(SecurityWarning, match="デバッグモード"), TestClient(app):
        pass


def test_ignore_can_target_a_single_location():
    app = quiet_app()
    app.get("/first")(lambda: {})
    app.get("/second")(lambda: {})

    class OneRoute(Config):
        ignore = Ignore(Security.AUTH_UNDEFINED, location="GET /first")

    findings = audit(app, config=OneRoute).findings
    assert [finding.location for finding in findings] == ["GET /second"]


def test_export_produces_importable_draft_and_never_overwrites(tmp_path):
    class Body(BaseModel):
        name: str

    def check():
        pass

    app = quiet_app()

    @app.api_route("/a-b", methods=["GET", "POST"], dependencies=[Depends(check)],
                   status_code=201, deprecated=True, response_model=Body)
    def item(body: Body):
        return body

    app.get("/a/b")(lambda: {})
    app.mount("/mounted", FastAPI())
    output = tmp_path / "generated.py"
    source = export_design(app, output=output)
    assert source == output.read_text(encoding="utf-8")
    assert "Observed dependency graph" in source and ".check" in source
    assert "Observed request models" in source and "Observed response model" in source
    assert "# Skipped 'Mount'" in source

    generated = ModuleType("generated")
    exec(compile(source, str(output), "exec"), vars(generated))
    assert generated.GetAB.auth is Auth.UNDEFINED
    assert generated.GetAB.status_code == 201
    assert generated.GetAB.deprecated
    assert generated.GetAB2.path == "/a/b"
    assert generated.PostAB.path == "/a-b"
    assert {finding.rule for finding in audit(app, design=generated).findings} == {
        Security.AUTH_UNDEFINED, Security.UNSUPPORTED_ROUTE,
    }
    with pytest.raises(FileExistsError):
        export_design(app, output=output)
    assert output.read_text(encoding="utf-8") == source


def test_cli_loads_local_module_and_uses_documented_exit_codes(tmp_path, monkeypatch, capsys):
    (tmp_path / "service.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    assert main(["inspect", "service:app"]) == 0
    assert json.loads(capsys.readouterr().out)["openapi_url"] == "/openapi.json"
    assert main(["audit", "service:app", "--json"]) == 1
    assert not json.loads(capsys.readouterr().out)["passed"]
    assert main(["audit", "service:app", "--lang", "ja", "--json"]) == 1
    assert "が有効です。" in capsys.readouterr().out
    assert main(["export", "service:app", "--output", "design.py"]) == 0
    with pytest.raises(SystemExit) as overwrite:
        main(["export", "service:app", "--output", "design.py"])
    assert overwrite.value.code == 2
    with pytest.raises(SystemExit) as error:
        main(["audit", "service:missing"])
    assert error.value.code == 2
