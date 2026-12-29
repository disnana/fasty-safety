from collections.abc import Iterator
from contextlib import asynccontextmanager
from enum import StrEnum
import json
from importlib.metadata import version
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
    Language, SecurityWarning, audit, export_design, inspect, protect, register, require_owner,
    require_permission, require_role,
)
from fasty_safety import _i18n
from fasty_safety.cli import main


def quiet_app(**kwargs):
    app = FastAPI(openapi_url=None, **kwargs)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
    return app


def test_compact_inspection_tracks_declared_sources_and_keeps_distinct_calls(monkeypatch, capsys):
    from fastapi import Cookie
    from fasty_safety import cli

    class Body(BaseModel):
        value: str

    def make():
        def load(request: Request, token: str = Header("private-header"), sid: str = Cookie("private-cookie")):
            return None
        return load

    first = make()
    app = quiet_app()

    @app.post("/items/{item}", dependencies=[Depends(first), Depends(first), Depends(make())])
    def write(item: int, body: Body, q: str = "private-query", other=Depends(first, use_cache=False)):
        return {}

    monkeypatch.setattr(cli, "load_app", lambda _: app)
    assert main(["inspect", "example:app", "--compact"]) == 0
    raw = capsys.readouterr().out
    assert "private-" not in raw
    data = json.loads(raw)
    route, = data["routes"]
    assert route["dependencies"] == [0, 0, 1, 2]
    assert [d["use_cache"] for d in data["dependency_catalog"]] == [True, True, False]
    assert {x["source"] for x in route["input_sources"]} == {"path", "query", "body"}
    assert {x["source"] for x in data["dependency_catalog"][0]["input_sources"]} == {
        "request", "cookie", "header",
    }
    assert inspect(app).routes[0].dependencies[0].input_sources[0].name == "token"
    for lang, heading in (("ja", "依存関数"), ("en", "Dependencies")):
        assert main(["inspect", "example:app", "--text", "--lang", lang]) == 0
        text = capsys.readouterr().out
        assert heading in text and "POST /items/{item}" in text
        assert "header:token" in text and "use_cache=False" in text
        assert "private-" not in text
    with pytest.raises(SystemExit):
        main(["inspect", "example:app", "--compact", "--text"])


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
            assert any(item.rule is Security.AUTH_MISMATCH for item in audit(app).findings)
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


def test_standard_role_check_requires_the_declared_enum_member():
    class Role(StrEnum):
        ADMIN = "admin"

    class OtherRole(StrEnum):
        ADMIN = "admin"

    def current_role() -> Role:
        return Role.ADMIN

    check = require_role(Role.ADMIN, current_role=current_role)
    assert check(Role.ADMIN) is None
    for actual in (None, "admin", OtherRole.ADMIN):
        with pytest.raises(HTTPException) as error:
            check(actual)
        assert error.value.status_code == 403
    with pytest.raises(ValueError, match="nonempty"):
        require_role(" ", current_role=current_role)

    def authenticate() -> None:
        pass

    class Report(Endpoint, method=GET, path="/reports"):
        auth = Auth.REQUIRED
        dependencies = authenticate
        checks = check
        handler = staticmethod(lambda: {})

    app = quiet_app()
    register(app, Report)
    assert audit(app).passed
    document = json.loads(export_design(app, format="json"))
    role_check, = document["endpoints"][0]["checks"]
    assert role_check["required_role"].endswith(".Role.ADMIN")
    assert role_check["role_source"].endswith(".current_role")

    app.dependency_overrides[current_role] = lambda: None
    findings = audit(app, language="en").findings
    assert [finding.rule for finding in findings] == [Security.AUTH_MISMATCH]
    assert "current_role" in findings[0].message


def test_standard_permission_check_requires_exact_grant_and_audits_its_source():
    class Permission(StrEnum):
        READ = "report:read"

    class OtherPermission(StrEnum):
        READ = "report:read"

    async def current_permissions() -> frozenset[Permission]:
        return frozenset({Permission.READ})

    check = require_permission(Permission.READ, current_permissions=current_permissions)
    assert check([Permission.READ]) is None
    for actual in (None, [], "report:read", {"report:read": True}, {"*"}, {"report:read"}, {OtherPermission.READ}):
        with pytest.raises(HTTPException) as error:
            check(actual)
        assert error.value.status_code == 403
    with pytest.raises(ValueError, match="nonempty"):
        require_permission(" ", current_permissions=current_permissions)

    def authenticate() -> None:
        pass

    class Report(Endpoint, method=GET, path="/permission-report"):
        auth = Auth.REQUIRED
        dependencies = authenticate
        checks = check
        handler = staticmethod(lambda: {})

    app = quiet_app()
    register(app, Report)
    assert audit(app).passed
    with TestClient(app) as client:
        assert client.get("/permission-report").status_code == 200
    document = json.loads(export_design(app, format="json"))
    permission_check, = document["endpoints"][0]["checks"]
    assert permission_check["required_permission"].endswith(".Permission.READ")
    assert permission_check["permission_source"].endswith(".current_permissions")
    assert "required_permission=" in export_design(app, format="md")

    app.dependency_overrides[current_permissions] = lambda: None
    findings = audit(app, language="en").findings
    assert [finding.rule for finding in findings] == [Security.AUTH_MISMATCH]
    assert "current_permissions" in findings[0].message


def test_standard_owner_check_fails_closed_and_audits_identity_sources():
    def actor_id() -> int:
        return 42

    async def owner_id() -> int:
        return 42

    check = require_owner(actor_id=actor_id, owner_id=owner_id)
    assert check(42, 42) is None
    assert check("account", "account") is None
    for actor, owner in ((None, None), (True, 1), (42, "42"), (41, 42), ("", "")):
        with pytest.raises(HTTPException) as error:
            check(actor, owner)
        assert error.value.status_code == 403
    with pytest.raises(ValueError, match="separate dependencies"):
        require_owner(actor_id=actor_id, owner_id=actor_id)

    class Report(Endpoint, method=GET, path="/owned"):
        auth = Auth.REQUIRED
        dependencies = actor_id
        checks = check
        handler = staticmethod(lambda: {})

    app = quiet_app()
    register(app, Report)
    assert audit(app).passed
    assert TestClient(app).get("/owned").status_code == 200
    document = json.loads(export_design(app, format="json"))
    owner_check, = document["endpoints"][0]["checks"]
    assert owner_check["actor_id_source"].endswith(".actor_id")
    assert owner_check["owner_id_source"].endswith(".owner_id")
    assert [case["condition"] for case in document["endpoints"][0]["suggested_cases"]] == [
        "different_owner", "missing_owner", "missing_actor",
    ]
    assert document["endpoints"][0]["suggested_cases"][2]["requirement"] == owner_check["actor_id_source"]
    assert "Return no authenticated actor ID" in export_design(app, format="md", language="en")
    assert "認証済みの本人 ID" in export_design(app, format="md", language="ja")

    app.dependency_overrides[owner_id] = lambda: None
    findings = audit(app, language="en").findings
    assert [finding.rule for finding in findings] == [Security.AUTH_MISMATCH]
    assert "owner_id" in findings[0].message


@pytest.mark.parametrize(("actor", "owner"), [(None, None), (None, 1), (1, None)])
def test_missing_identity_rejects_the_http_request(actor, owner):
    def authenticate() -> None:
        pass

    def actor_id() -> int | None:
        return actor

    def owner_id() -> int | None:
        return owner

    class Resource(Endpoint, method=GET, path="/owned"):
        auth = Auth.REQUIRED
        dependencies = authenticate
        checks = require_owner(actor_id=actor_id, owner_id=owner_id)

    @Resource.bind
    def read_resource() -> None:
        pytest.fail("The handler ran without verified ownership")

    app = quiet_app()
    register(app, Resource)
    with TestClient(app) as client:
        assert client.get("/owned").status_code == 403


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


def test_annotation_only_models_are_reviewable_without_redeclaring_them(tmp_path):
    from fasty_safety._baseline import compare_design

    class Body(BaseModel):
        name: str

    class Echo(Endpoint, method=POST, path="/echo"):
        auth = Auth.PUBLIC

    @Echo.bind
    def echo(body: Body) -> list[Body]:
        return [body]

    app = quiet_app()
    register(app, Echo)
    data = json.loads(export_design(app, format="json", include_audit=False))
    row, = data["endpoints"]
    assert row["request"] is row["response"] is None
    observed, = row["observed_models"]
    body, = observed["request_models"]
    assert body.endswith(".Body")
    assert observed["response_model"] == inspect(app).routes[0].response_model == f"builtins.list[{body}]"
    assert "Observed response model" in export_design(app, format="md", language="en")

    baseline = tmp_path / "design.json"
    baseline.write_text(json.dumps(data))
    assert compare_design(app, Echo, baseline) == []
    observed["response_model"] = "builtins.list[builtins.str]"
    baseline.write_text(json.dumps(data))
    change, = compare_design(app, Echo, baseline)
    assert change["fields"] == ["observed_models"]
    assert change["model_changes"]["before"] == [observed]
    assert change["model_changes"]["after"][0]["response_model"] == f"builtins.list[{body}]"
    del row["observed_models"]
    baseline.write_text(json.dumps(data))
    assert compare_design(app, Echo, baseline) == []


def test_fields_detect_same_name_drift_without_values_or_excluded_outputs(tmp_path):
    from typing import Literal
    from pydantic import Field, computed_field
    from fasty_safety._baseline import compare_design

    class Item(BaseModel):
        label: str = Field(alias="title", examples=["private-example"])
        kind: Literal["private-choice"] = "private-choice"
        secret: str = Field(default="private-default", exclude=True)
        counter: int = Field(default_factory=lambda: pytest.fail("default factory executed"))

        @computed_field
        @property
        def length(self) -> int:
            return len(self.label)

    class Payload(BaseModel):
        items: list[Item]

    class Echo(Endpoint, method=POST, path="/echo"):
        auth = Auth.PUBLIC

        @staticmethod
        def handler(body: Payload) -> Payload:
            return body

    app = quiet_app()
    register(app, Echo)
    raw = export_design(app, format="json")
    assert "private-" not in raw
    data = json.loads(raw)
    model, = data["endpoints"][0]["observed_models"]
    key = f"{Item.__module__}.{Item.__qualname__}"
    inputs = model["request_fields"][key]
    assert inputs[0] == {"name": "title", "type": "builtins.str", "required": True}
    assert inputs[1]["required"] is False
    outputs = model["response_fields"][key]
    assert [field["name"] for field in outputs] == ["title", "kind", "counter", "length"]
    outputs.pop()
    baseline = tmp_path / "before.json"
    baseline.write_text(json.dumps(data))
    change, = compare_design(app, Echo, baseline)
    assert change["fields"] == ["observed_models"]
    assert change["model_changes"]["before"] != change["model_changes"]["after"]


def test_generic_model_names_redact_literal_values():
    from typing import Generic, Literal, TypeVar
    from fasty_safety.inspection import _model_name

    T = TypeVar("T")

    class Envelope(BaseModel, Generic[T]):
        data: T

    name = _model_name(Envelope[Literal["private-value"]])
    assert "private-value" not in name
    assert "Envelope" in name


def test_registration_is_atomic_and_invalidates_cached_openapi():
    # The legacy FastAPI encoder checks v1 models via Pydantic's __fields__ shim.
    if version("fastapi").startswith("0.121.") and version("pydantic").startswith("2.9."):
        import warnings
        from pydantic.warnings import PydanticDeprecatedSince20

        warnings.filterwarnings(
            "ignore", "The `__fields__` attribute is deprecated",
            PydanticDeprecatedSince20, r"pydantic\.main$",
        )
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
    assert all(finding.rule is not Security.MISSING_ROUTE for finding in audit(app).findings)
    register(app, First)
    assert "/first" in app.openapi()["paths"]
    with pytest.raises(ValueError, match="conflicts"):
        register(app, First)


def test_audit_reuses_registered_designs_and_checks_routes_added_separately():
    class First(Endpoint, method=GET, path="/first"):
        auth = Auth.PUBLIC

    class Second(Endpoint, method=GET, path="/second"):
        auth = Auth.PUBLIC

    app = quiet_app()
    other = quiet_app()
    First.bind(lambda: {})
    Second.bind(lambda: {})
    register(app, First)
    register(app, (endpoint for endpoint in [Second]))
    register(other, Second)
    assert audit(app).passed
    assert audit(other).passed

    app.get("/plain")(lambda: {})
    assert [(item.rule, item.location) for item in audit(app).findings] == [
        (Security.UNDESIGNED_ROUTE, "GET /plain"),
    ]
    assert {item.location for item in audit(app, design=First).findings} == {
        "GET /plain", "GET /second",
    }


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


def test_prefix_applies_to_every_design_consumer():
    class Group(Endpoint):
        prefix = "/teams/{team_id}"
        auth = Auth.PUBLIC

    class Team(Group, method=GET, path="/info"):
        pass

    @Team.bind
    def team(team_id: int):
        return team_id

    class Members(GET("/members"), Group):
        handler = staticmethod(team)

    app = quiet_app()
    register(app, (Team, Members))
    assert audit(app).passed
    with TestClient(app) as client:
        assert client.get("/teams/42/info").json() == 42
        assert client.get("/teams/42/members").json() == 42
    assert [item["path"] for item in json.loads(export_design(app, format="json"))["endpoints"]] == [
        "/teams/{team_id}/info", "/teams/{team_id}/members",
    ]
    for invalid in ("teams", "/teams/", "//teams", "/teams?x"):
        Group.prefix = invalid
        with pytest.raises(ValueError, match="prefix"):
            register(quiet_app(), Team)


def test_optional_public_purpose_and_response_rules():
    class Review(Config):
        require_public_purpose = True
        require_response_model = True

    class Public(Endpoint):
        auth = Auth.PUBLIC

    class Raw(Public, method=GET, path="/raw"):
        purpose = " "
        handler = staticmethod(lambda: {})

    class Empty(Public, method=POST, path="/empty"):
        purpose = "Acknowledge events"
        status_code = 204
        handler = staticmethod(lambda: None)

    class Typed(Public, method=GET, path="/typed"):
        purpose = "Report readiness"

    @Typed.bind
    def ready() -> dict[str, bool]:
        return {"ready": True}

    app = quiet_app()
    register(app, [Raw, Empty, Typed])
    assert audit(app).passed
    report = audit(app, config=Review, language="ja")
    assert [(issue.location, issue.rule) for issue in report.findings] == [
        ("GET /raw", Security.RESPONSE_MODEL), ("GET /raw", Security.PUBLIC_PURPOSE),
    ]
    assert "公開理由" in report.summary()
    assert "DES003" in export_design(app, format="md", config=Review)


def test_ignore_can_target_a_single_location():
    app = quiet_app()
    app.get("/first")(lambda: {})
    app.get("/second")(lambda: {})

    class OneRoute(Config):
        ignore = Ignore(Security.AUTH_UNDEFINED, location="GET /first")

    findings = audit(app, config=OneRoute).findings
    assert [finding.location for finding in findings] == ["GET /second"]


def test_strict_ignores_require_scoped_documented_exceptions():
    app = quiet_app()
    app.get("/first")(lambda: {})
    app.get("/second")(lambda: {})

    class Strict(Config):
        strict_ignores = True
        ignore = Ignore(Security.AUTH_UNDEFINED, "Migration", location="GET /first")

    assert [item.location for item in audit(app, config=Strict).findings] == ["GET /second"]
    for invalid in (
        Security.AUTH_UNDEFINED,
        Ignore(Security.AUTH_UNDEFINED, "Migration"),
        Ignore(Security.AUTH_UNDEFINED, "Migration", location=" "),
        Ignore(Security.AUTH_UNDEFINED, " ", location="GET /first"),
    ):
        Strict.ignore = invalid
        with pytest.raises(ValueError, match="reason and location"):
            audit(app, config=Strict, language="en")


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
    source = export_design(app, output=output, language="en")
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


def test_export_documents_registered_policy_and_required_cases(tmp_path):
    def authenticate():
        pass

    def require_admin():
        pass

    class Admin(Endpoint):
        auth = Auth.REQUIRED
        dependencies = authenticate
        roles = "admin"
        authorization = Authorization(roles=require_admin)

    class Report(Admin, method=GET, path="/reports"):
        purpose = "管理レポート | 社内\n向け"
        authorization_cases = ("他の組織のレポートは拒否する",)
        handler = staticmethod(lambda: {})

    app = quiet_app()
    register(app, Report)
    data = json.loads(export_design(app, format="json"))
    assert data["schema_version"] == 1 and data["source"] == "registered"
    route, = data["endpoints"]
    assert route["auth"] == "required"
    assert route["auth_declared_by"].endswith(".Admin")
    assert route["authorization"][0]["allowed"] == ["admin"]
    assert route["authorization"][0]["dependency"]["callable"].endswith(".require_admin")
    assert set(route["required_authorization_cases"]) == {
        "GET /reports [allowed]", "GET /reports [anonymous]", "GET /reports [forbidden]",
        "他の組織のレポートは拒否する",
    }

    output = tmp_path / "design.md"
    markdown = export_design(app, format="md", output=output, language="en")
    assert "管理レポート &#124; 社内<br>向け" in markdown
    assert "- [ ] Verify <code>GET /reports [forbidden]</code>" in markdown
    assert "[x]" not in markdown
    with pytest.raises(FileExistsError):
        export_design(app, format="json", output=output)
    assert output.read_text(encoding="utf-8") == markdown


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


def test_cli_exports_an_explicit_design_without_assuming_authentication(tmp_path, monkeypatch, capsys):
    (tmp_path / "export_service.py").write_text(
        "from fastapi import FastAPI\n"
        "from fasty_safety import GET, Endpoint\n"
        "app = FastAPI()\n"
        "class Draft(Endpoint, method=GET, path='/planned'):\n"
        "    pass\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    args = ["export", "export_service:app", "--format", "json"]
    with pytest.raises(SystemExit) as missing:
        main(args)
    assert missing.value.code == 2
    capsys.readouterr()
    assert main([*args, "--design", "export_service"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["source"] == "explicit"
    assert data["endpoints"][0]["auth"] == "undefined"
    assert main(["export", "export_service:app", "--format", "md", "--design", "export_service", "--lang", "en"]) == 0
    assert "- [ ] Decide whether authentication is required." in capsys.readouterr().out
    assert main([*args, "--design", "export_service", "--check", "--lang", "ja"]) == 1
    report = json.loads(capsys.readouterr().out)["audit"]
    assert not report["passed"]
    assert report["structure_passed"] is False and report["behavior"] == "not_run"
    assert any(finding["message"] == "設計で宣言したルートが登録されていません。" for finding in report["findings"])
    assert main([*args, "--design", "export_service", "--no-audit"]) == 0
    assert "audit" not in json.loads(capsys.readouterr().out)
    assert main(["export", "export_service:app", "--lang", "ja"]) == 0
    generated = capsys.readouterr().out
    assert "# アプリの構造監査" in generated
    compile(generated, "draft.py", "exec")
