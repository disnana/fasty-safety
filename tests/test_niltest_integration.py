from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from niltest import _config

from docs.examples import niltest_authorization
from docs.examples.niltest_authorization import AdminReport, app, run_authorization_cases
from fasty_safety import GET, export_design
from fasty_safety._audit_target import _review_suggestions
from fasty_safety._evidence import capture_authorization_evidence
from fasty_safety.cli import main
from fasty_safety.niltest import assert_authorization_coverage, record_authorization_evidence


EXAMPLE = "docs.examples.niltest_authorization"


def test_niltest_gate_requires_passing_http_results_for_all_outcomes(monkeypatch):
    monkeypatch.setattr(_config, "_MODE", "test")
    result = run_authorization_cases(app)
    scenario, = result.scenarios
    assert {case.actual for case in scenario.cases} == {"401", "403", "200"}
    assert_authorization_coverage(app, result=result)

    without_forbidden = replace(scenario, cases=tuple(
        case for case in scenario.cases if not case.name.endswith("[forbidden]")
    ))
    incomplete = replace(result, scenarios=(without_forbidden,))
    assert incomplete.success
    with pytest.raises(AssertionError, match=r"\[forbidden\]"):
        assert_authorization_coverage(app, design=AdminReport, result=incomplete)

    failed = replace(scenario, cases=(
        replace(scenario.cases[0], status="failed"), *scenario.cases[1:],
    ))
    with pytest.raises(AssertionError, match="failed cases"):
        assert_authorization_coverage(
            app, design=AdminReport, result=replace(result, scenarios=(failed,)), language="en",
        )

    with pytest.raises(AssertionError, match="cross-tenant"):
        assert_authorization_coverage(
            app, design=AdminReport, result=result, required_cases=("cross-tenant",),
        )

    class RequireStateCheck(AdminReport):
        authorization_cases = ("state unchanged after denial",)

    class Report(RequireStateCheck, method=GET, path="/report"):
        authorization_cases = ()

    with pytest.raises(AssertionError, match="state unchanged after denial"):
        assert_authorization_coverage(app, design=Report, result=result)


def test_cli_combines_niltest_and_structure_as_json(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(_config, "_MODE", "test")
    args = ["audit", f"{EXAMPLE}:app", "--niltest", f"{EXAMPLE}:run_authorization_cases", "--json"]
    assert main(args) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "passed": True, "findings": [],
        "structure_passed": True, "behavior": "passed",
        "niltest": {"passed": True, "passed_cases": 4, "failed_cases": 0, "problems": []},
    }
    assert "Report access" in captured.err
    assert main(["audit", f"{EXAMPLE}:app", "--json"]) == 0
    without_runner = json.loads(capsys.readouterr().out)
    assert without_runner["structure_passed"] and without_runner["behavior"] == "not_run"
    required = ["--config", f"{EXAMPLE}:CIConfig"]
    assert main(["audit", f"{EXAMPLE}:app", *required, "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        **without_runner, "passed": False, "behavior_required": True, "reasons": ["behavior_not_run"],
    }
    assert main(["audit", f"{EXAMPLE}:app", *required, "--lang", "ja"]) == 1
    assert "挙動テストは必須です" in capsys.readouterr().out
    assert main([*args, *required]) == 0
    assert json.loads(capsys.readouterr().out)["behavior_required"] is True

    def incomplete_runner(application):
        result = run_authorization_cases(application)
        scenario, = result.scenarios
        return replace(result, scenarios=(replace(scenario, cases=scenario.cases[:1]),))

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", incomplete_runner)
    assert main([*args, "--design", EXAMPLE]) == 1
    incomplete = json.loads(capsys.readouterr().out)
    assert incomplete["findings"] == []
    assert incomplete["niltest"]["failed_cases"] == 0
    assert not incomplete["passed"]
    assert incomplete["structure_passed"] and incomplete["behavior"] == "failed"

    (tmp_path / "unbound_app.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as error:
        main(["audit", "unbound_app:app", "--niltest", f"{EXAMPLE}:run_authorization_cases"])
    assert error.value.code == 2


def test_reviewed_baseline_reports_changes_separately_from_test_results(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    baseline = tmp_path / "design.json"
    args = ["audit", f"{EXAMPLE}:app", "--baseline", str(baseline)]
    assert main(["export", f"{EXAMPLE}:app", "--format", "json", "--output", str(baseline)]) == 0
    assert main([*args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["design_changes"] == []

    document = json.loads(baseline.read_text(encoding="utf-8"))
    row, = document["endpoints"]
    assert row.pop("suggested_cases") == [
        {"condition": "different_role", "requirement": "admin", "expected": "deny"},
        {"condition": "missing_permission", "requirement": "report:read", "expected": "deny"},
    ]
    baseline.write_text(json.dumps(document), encoding="utf-8")
    assert main([*args, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["design_changes"] == []
    assert "拒否テストの候補" in export_design(app, format="md", language="ja")
    row["checks"][-1]["required_permission"] = "report:export"
    baseline.write_text(json.dumps(document), encoding="utf-8")
    assert main([*args, "--niltest", f"{EXAMPLE}:run_authorization_cases", "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["structure_passed"] and report["behavior"] == "passed" and not report["passed"]
    change, = report["design_changes"]
    assert change.pop("next_tests") == [
        {"condition": "different_role", "case_name": None, "reason": "unverified"},
        {"condition": "missing_permission", "case_name": None, "reason": "unverified"},
    ]
    assert main([*args, "--summary"]) == 1
    pending, = json.loads(capsys.readouterr().out)["design_changes"]
    assert {task["case_name"] for task in pending["next_tests"]} == set(row["required_authorization_cases"])
    assert {task["reason"] for task in pending["next_tests"]} == {"not_run"}
    access = change.pop("access_changes")
    assert change == {"method": "GET", "path": "/admin/report", "kind": "changed", "fields": ["checks"]}
    assert access["checks"]["before"][-1]["required_permission"] == "report:export"
    assert access["checks"]["after"][-1]["required_permission"] == "report:read"
    row["path"] = "/old"
    baseline.write_text(json.dumps(document), encoding="utf-8")
    assert main([*args, "--lang", "ja"]) == 1
    summary = capsys.readouterr().out
    assert "[追加] GET /admin/report" in summary and "[削除] GET /old" in summary

    document["endpoints"].append(row)
    for invalid in (document, {"schema_version": 2, "endpoints": []}, {"schema_version": 1, "endpoints": [{}]}):
        baseline.write_text(json.dumps(invalid), encoding="utf-8")
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 2


def test_route_context_scopes_details_and_preserves_overall_verdict(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(_config, "_MODE", "test")
    args = ["audit", f"{EXAMPLE}:app", "--context", "get", "/admin/report"]
    assert main([*args, "--niltest", f"{EXAMPLE}:run_authorization_cases"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["application"]["behavior"] == "passed"
    context = result["context"]
    assert context["routes"][0]["handler"].endswith(".report")
    locations = context["locations"]
    assert locations["design"]["file"] == "docs/examples/niltest_authorization.py"
    registered, = locations["registered"]
    assert registered["order"] == context["routes"][0]["order"]
    assert registered["handler"]["file"] == locations["design"]["file"]
    assert registered["handler"]["line"] > locations["design"]["line"] > 0
    auth_location, = [
        dep["source"] for dep in registered["dependencies"] if dep["callable"].endswith(".authenticate")
    ]
    assert auth_location["file"] == locations["design"]["file"]
    assert 0 < auth_location["line"] < locations["design"]["line"]
    assert context["declaration"]["checks"][0]["required_role"] == "admin"
    authentication, role, permission = context["dependency_sources"]
    assert authentication["attribute"] == "dependencies"
    assert authentication["dependency"]["callable"].endswith(".authenticate")
    assert authentication["inherited"]
    assert role["attribute"] == "checks" and role["inherited"]
    assert role["declared_by"].endswith(".AdminEndpoint")
    assert role["dependency"]["required_role"] == "admin"
    assert permission["attribute"] == "checks" and not permission["inherited"]
    assert permission["declared_by"].endswith(".AdminReport")
    assert permission["dependency"]["required_permission"] == "report:read"
    assert list(context["case_statuses"].values()) == [["passed"]] * 4
    assert context["case_review"] == {"missing": [], "repeated": [], "not_passed": []}
    assert context["case_evidence"] == {}
    assert [item["status"] for item in context["suggestion_review"]] == ["unverified", "unverified"]

    baseline = tmp_path / "other.json"
    document = json.loads(export_design(app, format="json"))
    document["endpoints"].append({**document["endpoints"][0], "path": "/other"})
    baseline.write_text(json.dumps(document), encoding="utf-8")
    assert main([*args, "--baseline", str(baseline)]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["application"]["change_count"] == 1
    assert result["design_changes"] == [] and result["context"]["case_statuses"] is None
    assert result["context"]["case_review"] is None
    assert result["context"]["case_evidence"] is None
    assert "/other" not in json.dumps(result)
    with pytest.raises(SystemExit) as error:
        main([*args[:-1], "/missing"])
    assert error.value.code == 2


def test_route_context_links_observed_guard_condition_to_a_passing_case(monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    args = ["audit", f"{EXAMPLE}:app", "--context", "GET", "/admin/report"]
    assert main([*args, "--niltest", f"{EXAMPLE}:run_guard_evidence"]) == 0
    report = json.loads(capsys.readouterr().out)["context"]
    role, permission = report["guard_review"]
    assert (role["condition_id"], permission["condition_id"]) == (
        "check-1/different_role", "check-2/missing_permission",
    )
    for check, review in zip(report["dependency_sources"][1:], (role, permission), strict=True):
        assert check["guard_id"] == review["guard_id"]
        assert review["status"] == "denial_verified"
        name, = review["case_names"]
        observation, = report["case_evidence"][name]
        assert observation["guard_decisions"] == [{
            "method": "GET", "path": "/admin/report", "guard_id": review["guard_id"],
            "condition_id": review["condition_id"], "condition": review["condition"], "status_code": 403,
        }]
    from fasty_safety._audit_target import _review_guards

    # A second guard of the same kind does not inherit the first guard's evidence.
    declaration = report["declaration"]
    declaration["checks"].append(declaration["checks"][1])
    for observations in report["case_evidence"].values():
        for observation in observations:
            observation["http_statuses"] = tuple(observation["http_statuses"])
    reviews = _review_guards(
        "GET", "/admin/report", declaration, report["case_statuses"], report["case_evidence"],
    )
    assert reviews[-1]["condition_id"] == "check-3/missing_permission"
    assert reviews[-1]["status"] == "unverified"

    assert main([*args, "--niltest", f"{EXAMPLE}:run_authorization_cases"]) == 0
    report = json.loads(capsys.readouterr().out)["context"]
    assert [review["status"] for review in report["guard_review"]] == ["unverified", "unverified"]


@pytest.mark.parametrize(
    ("runner", "expected_behavior", "exit_code", "reason"),
    [
        ("run_guard_evidence", "passed", 0, None),
        ("run_authorization_cases", "passed", 1, "missing_matching_guard_denial"),
        (None, "not_run", 1, "niltest_not_run"),
    ],
)
def test_required_guard_evidence_controls_audit_exit(monkeypatch, capsys, runner, expected_behavior, exit_code, reason):
    monkeypatch.setattr(_config, "_MODE", "test")
    args = ["audit", f"{EXAMPLE}:app", "--config", f"{EXAMPLE}:GuardEvidenceConfig"]
    if runner:
        args.extend(["--niltest", f"{EXAMPLE}:{runner}"])
    for mode in ("--json", "--summary", "--context"):
        detail = [mode, "GET", "/admin/report"] if mode == "--context" else [mode]
        assert main([*args, *detail]) == exit_code
        data = json.loads(capsys.readouterr().out)
        verdict = data if mode == "--json" else data["application"]
        assert verdict["structure_passed"] is True
        assert verdict["behavior"] == expected_behavior
        report = verdict["guard_evidence_review"]
        assert report["required_count"] == 2
        assert report["verified_count"] == (0 if reason else 2)
        assert report["passed"] is (not reason)
        expected = [
            {"method": "GET", "path": "/admin/report", "condition_id": condition, "reason": reason}
            for condition in ("check-1/different_role", "check-2/missing_permission")
        ] if reason else []
        assert report["problems"] == expected
        assert ("guard_evidence_failed" in verdict.get("reasons", [])) is bool(reason)
        if mode == "--summary":
            assert data["review_queue"] == ([{
                "method": "GET", "path": "/admin/report", "priority": "high", "reason": reason,
                "next_action": "run_niltest" if runner is None else "verify_guard_denial",
            }] if reason else [])


def test_batch_context_runs_niltest_once_and_keeps_removed_routes(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(_config, "_MODE", "test")
    baseline = tmp_path / "reviewed.json"
    document = json.loads(export_design(app, format="json"))
    document["endpoints"].append({**document["endpoints"][0], "path": "/old"})
    baseline.write_text(json.dumps(document), encoding="utf-8")
    calls = 0

    def counted_runner(application):
        nonlocal calls
        calls += 1
        return run_authorization_cases(application)

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", counted_runner)
    args = [
        "audit", f"{EXAMPLE}:app", "--baseline", str(baseline),
        "--niltest", f"{EXAMPLE}:run_authorization_cases",
        "--context", "GET", "/old", "--context", "get", "/admin/report",
        "--context", "GET", "/admin/report",
    ]
    assert main(args) == 1
    report = json.loads(capsys.readouterr().out)
    assert calls == 1
    assert report["application"]["behavior"] == "passed"
    assert not report["application"]["passed"]
    assert report["application"]["change_count"] == 1
    removed, active = report["route_contexts"]
    assert removed["context"]["path"] == "/old"
    assert removed["context"]["routes"] == []
    assert removed["context"]["locations"] == {"design": None, "registered": []}
    assert removed["context"]["case_review"] is None
    assert removed["design_changes"][0]["kind"] == "removed"
    assert active["context"]["path"] == "/admin/report"
    assert active["context"]["routes"][0]["handler"].endswith(".report")
    assert active["context"]["case_review"] == {"missing": [], "repeated": [], "not_passed": []}
    assert active["design_changes"] == []
    with pytest.raises(SystemExit) as error:
        main([*args, "--context", "GET", "/unknown"])
    assert error.value.code == 2 and calls == 1


def test_ai_context_identifies_incomplete_niltest_evidence(monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    observed = run_authorization_cases(app)
    capsys.readouterr()
    scenario, = observed.scenarios
    missing, repeated, failed, passed = scenario.cases
    result = replace(observed, scenarios=(replace(scenario, cases=(
        repeated, repeated, replace(failed, status="failed"), passed,
    )),))
    def report_with_evidence(_):
        record_authorization_evidence(missing.name, condition="anonymous", http_statuses=(401,))
        record_authorization_evidence(repeated.name, condition="different_role", http_statuses=(403,))
        record_authorization_evidence(
            passed.name, condition="allowed", http_statuses=(200,), state_unchanged=False,
        )
        return result

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", report_with_evidence)
    args = ["audit", f"{EXAMPLE}:app", "--niltest", f"{EXAMPLE}:run_authorization_cases"]
    assert main([*args, "--summary"]) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["application"]["behavior"] == "failed"
    assert summary["niltest"]["problem_count"] > 0
    assert main([*args, "--context", "GET", "/admin/report"]) == 1
    context = json.loads(capsys.readouterr().out)["context"]
    assert context["case_review"] == {
        "missing": [missing.name], "repeated": [repeated.name], "not_passed": [failed.name],
    }
    assert context["case_statuses"][passed.name] == ["passed"]
    assert context["case_evidence"] == {
        passed.name: [{"condition": "allowed", "http_statuses": [200], "state_unchanged": False}],
    }


def test_authorization_evidence_does_not_export_raw_niltest_values(monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    observed = run_authorization_cases(app)
    capsys.readouterr()
    scenario, = observed.scenarios
    case, *others = scenario.cases
    private_value = "private-test-token-never-export"
    result = replace(observed, scenarios=(replace(scenario, cases=(
        replace(case, actual=private_value, expected=private_value), *others,
    )),))

    def runner(_):
        with pytest.raises(ValueError, match="HTTP status codes"):
            record_authorization_evidence(case.name, condition="anonymous", http_statuses=(private_value,))
        with pytest.raises(ValueError, match="Unknown authorization evidence condition"):
            record_authorization_evidence(case.name, condition=private_value, http_statuses=(401,))
        with pytest.raises(TypeError, match="must be a bool"):
            record_authorization_evidence(
                case.name, condition="anonymous", http_statuses=(401,), state_unchanged=private_value,
            )
        record_authorization_evidence(case.name, condition="anonymous", http_statuses=(401,))
        return result

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", runner)
    args = [
        "audit", f"{EXAMPLE}:app", "--context", "GET", "/admin/report",
        "--niltest", f"{EXAMPLE}:run_authorization_cases",
    ]
    assert main(args) == 0
    captured = capsys.readouterr()
    assert private_value not in captured.out
    context = json.loads(captured.out)["context"]
    assert context["case_evidence"] == {case.name: [{"condition": "anonymous", "http_statuses": [401]}]}


@pytest.mark.parametrize(
    ("results", "http_statuses", "duplicate", "expected"),
    [
        (["passed"], (403,), False, "denial_verified"),
        (["passed"], (422,), False, "request_rejected"),
        (["passed"], (200,), False, "unverified"),
        (["passed"], (403, 200), False, "unverified"),
        (["failed"], (403,), False, "unverified"),
        (["passed", "passed"], (403,), False, "unverified"),
        (["passed"], (403,), True, "ambiguous"),
    ],
)
def test_suggestion_review_requires_unambiguous_passing_denial(results, http_statuses, duplicate, expected):
    suggestions = [{"condition": "missing_owner", "requirement": "first", "expected": "deny"}]
    if duplicate:
        suggestions.append({"condition": "missing_owner", "requirement": "second", "expected": "deny"})
    reviews = _review_suggestions(
        suggestions, {"test": results},
        {"test": [{"condition": "missing_owner", "http_statuses": http_statuses}]},
    )
    assert [item["status"] for item in reviews] == [expected] * len(suggestions)
    if expected in {"denial_verified", "request_rejected"}:
        assert reviews[0]["case_names"] == ["test"]
    elif expected == "ambiguous" or results != ["passed"]:
        assert all(item["case_names"] == [] for item in reviews)


@pytest.mark.parametrize(
    ("comparison", "reason"),
    [(True, None), (None, "missing_comparison"), (False, "state_changed")],
)
def test_state_gate_reviews_each_denial_across_outputs(monkeypatch, capsys, comparison, reason):
    monkeypatch.setattr(_config, "_MODE", "test")
    monkeypatch.setattr(niltest_authorization.CIConfig, "require_unchanged_on_denial", True)

    def runner(application):
        result = run_authorization_cases(application)
        anonymous, member, permission, _ = result.scenarios[0].cases
        for case, condition in [(anonymous, "anonymous"), (member, "different_role"),
                                (permission, "missing_permission")]:
            record_authorization_evidence(
                case.name, condition=condition, http_statuses=(int(case.actual),), state_unchanged=True,
            )
        # One complete observation cannot cover another request with the same condition.
        record_authorization_evidence(
            member.name, condition="different_role", http_statuses=(403,), state_unchanged=comparison,
        )
        return result

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", runner)
    args = ["audit", f"{EXAMPLE}:app", "--config", f"{EXAMPLE}:CIConfig",
            "--niltest", f"{EXAMPLE}:run_authorization_cases"]
    for options in (["--json"], ["--summary"], ["--context", "GET", "/admin/report"]):
        assert main([*args, *options]) == int(reason is not None)
        output = json.loads(capsys.readouterr().out)
        verdict = output.get("application", output)
        assert verdict["behavior"] == "passed" and verdict["structure_passed"]
        review = verdict["state_review"]
        assert review["passed"] == verdict["passed"] == (reason is None)
        assert review["checked_count"] == (4 if reason is None else 3)
        assert review["problems"] == ([] if reason is None else [{
            "method": "GET", "path": "/admin/report", "condition": "different_role",
            "case_name": "GET /admin/report [forbidden]", "reason": reason,
        }])


def test_next_tests_identifies_only_the_changed_routes_state_gap(monkeypatch, capsys, tmp_path):
    from docs.examples import denial_state

    monkeypatch.setattr(_config, "_MODE", "test")
    record = denial_state.record_authorization_evidence

    def omit_member_comparison(name, **evidence):
        if evidence["condition"] == "different_role":
            evidence.pop("state_unchanged")
        record(name, **evidence)

    monkeypatch.setattr(denial_state, "record_authorization_evidence", omit_member_comparison)
    data = json.loads(export_design(denial_state.app, format="json"))
    data["endpoints"][0]["checks"][0]["required_role"] = "previous"
    baseline = tmp_path / "before.json"
    baseline.write_text(json.dumps(data))
    module = denial_state.__name__
    assert main(["audit", f"{module}:app", "--config", f"{module}:CIConfig",
                 "--baseline", str(baseline), "--niltest", f"{module}:run_cases", "--summary"]) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["application"]["behavior"] == "passed"
    change, = summary["design_changes"]
    assert change["next_tests"] == [{
        "condition": "different_role", "case_name": "POST /admin/publish [forbidden]",
        "reason": "missing_comparison",
    }]


def test_state_gate_requires_runner_and_denials_even_when_cases_pass(monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    monkeypatch.setattr(niltest_authorization.CIConfig, "require_behavior_tests", False)
    monkeypatch.setattr(niltest_authorization.CIConfig, "require_unchanged_on_denial", True)
    args = ["audit", f"{EXAMPLE}:app", "--config", f"{EXAMPLE}:CIConfig"]
    assert main([*args, "--json"]) == 1
    skipped = json.loads(capsys.readouterr().out)
    assert skipped["behavior_required"] and skipped["behavior"] == "not_run"
    assert not skipped["state_review"]["passed"]
    args.extend(["--niltest", f"{EXAMPLE}:run_authorization_cases"])
    assert main([*args, "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["niltest"]["passed"]
    problems = result["state_review"]["problems"]
    assert {item["reason"] for item in problems} == {"unverified_denial"}
    assert {item["condition"] for item in problems} == {
        "different_role", "missing_permission", "anonymous", "forbidden",
    }
    assert main([*args, "--lang", "ja"]) == 1
    assert "拒否後の状態維持" in capsys.readouterr().out


def test_state_gate_does_not_accept_validation_as_guard_evidence(monkeypatch, capsys):
    monkeypatch.setattr(_config, "_MODE", "test")
    monkeypatch.setattr(niltest_authorization.CIConfig, "require_unchanged_on_denial", True)

    def runner(application):
        result = run_authorization_cases(application)
        anonymous, member, permission, _ = result.scenarios[0].cases
        for case, condition, status in [
            (anonymous, "anonymous", 401), (member, "different_role", 403),
            (permission, "missing_permission", 422),
        ]:
            record_authorization_evidence(
                case.name, condition=condition, http_statuses=(status,), state_unchanged=True,
            )
        return result

    monkeypatch.setattr(niltest_authorization, "run_authorization_cases", runner)
    assert main(["audit", f"{EXAMPLE}:app", "--config", f"{EXAMPLE}:CIConfig",
                 "--niltest", f"{EXAMPLE}:run_authorization_cases", "--json"]) == 1
    review = json.loads(capsys.readouterr().out)["state_review"]
    assert review["checked_count"] == 3
    problem, = review["problems"]
    assert problem["condition"] == "missing_permission"
    assert problem["reason"] == "unverified_denial"


@pytest.mark.parametrize(("old", "new"), [(None, 1024), (1024, None), (1024, 512)])
def test_length_delta_verbose_and_exit_reasons(monkeypatch, capsys, tmp_path, old, new):
    from pydantic import BaseModel, Field
    from fastapi import FastAPI
    from fasty_safety import POST, Auth, Endpoint, register
    from starlette.middleware.trustedhost import TrustedHostMiddleware

    def service(limit):
        class LoginBody(BaseModel):
            password: str = Field(min_length=1, max_length=limit, examples=["private-example"])

        class Login(Endpoint, method=POST, path="/login"):
            auth = Auth.PUBLIC
            purpose = "Sign in"

            @staticmethod
            def handler(body: LoginBody) -> bool:
                return True

        application = FastAPI(openapi_url=None)
        application.add_middleware(TrustedHostMiddleware, allowed_hosts=["testserver"])
        register(application, Login)
        return application

    baseline = tmp_path / "before.json"
    raw = export_design(service(old), format="json", output=baseline)
    assert "private-example" not in raw
    assert json.loads(raw)["audit"]["behavior"] == "not_run"
    current = service(new)
    monkeypatch.setattr("fasty_safety._audit_target.load_app", lambda _: current)
    args = ["audit", "example:app", "--baseline", str(baseline)]
    assert main([*args, "--json"]) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["reasons"] == ["design_changed"]
    change, = result["design_changes"]
    assert "model_changes" not in change
    delta, = change["model_delta"]
    assert delta["field"].endswith(".password.max_length")
    assert (delta["before"], delta["after"]) == (old, new)
    assert main([*args, "--lang", "ja"]) == 1
    report = capsys.readouterr().out
    assert "設計変更" in report and "password.max_length" in report
    if old is None or new is None:
        assert "—" in report and "None" not in report
    assert main([*args, "--context", "POST", "/login", "--verbose"]) == 1
    context = json.loads(capsys.readouterr().out)
    assert "model_changes" in context["design_changes"][0]
    assert main([*args, "--summary", "--config", f"{EXAMPLE}:CIConfig"]) == 1
    summary = json.loads(capsys.readouterr().out)
    assert summary["application"]["reasons"] == ["design_changed", "behavior_not_run"]
    assert summary["design_changes"][0]["model_delta"] == [delta]


def test_actor_evidence_requires_a_distinct_authenticated_case():
    suggestions = [{"condition": "missing_actor", "requirement": "actor_id", "expected": "deny"}]
    statuses = {"login": ["passed"], "owner": ["passed"], "actor": ["passed"]}
    with capture_authorization_evidence() as evidence:
        record_authorization_evidence("login", condition="anonymous", http_statuses=(401,))
        record_authorization_evidence("owner", condition="missing_owner", http_statuses=(401,))
        assert _review_suggestions(suggestions, statuses, evidence)[0]["status"] == "unverified"
        record_authorization_evidence("actor", condition="missing_actor", http_statuses=(401,))
    review, = _review_suggestions(suggestions, statuses, evidence)
    assert review["status"] == "denial_verified"
    assert review["case_names"] == ["actor"]


def test_suggestion_review_keeps_input_rejection_separate_from_guard_denial():
    reviews = _review_suggestions(
        [{"condition": "missing_owner", "requirement": "owner_id", "expected": "deny"}],
        {"input": ["passed"], "guard": ["passed"]},
        {
            "input": [{"condition": "missing_owner", "http_statuses": (422,), "state_unchanged": True}],
            "guard": [{"condition": "missing_owner", "http_statuses": (401,), "state_unchanged": True}],
        },
    )
    review, = reviews
    assert review["status"] == "denial_verified"
    assert review["case_names"] == ["guard"]
    assert review["request_rejection_case_names"] == ["input"]


def test_audit_summary_keeps_app_verdict_and_indexes_details(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(_config, "_MODE", "test")
    args = ["audit", f"{EXAMPLE}:app"]
    assert main([*args, "--summary"]) == 0
    clean = json.loads(capsys.readouterr().out)
    assert clean["schema_version"] == 1
    assert clean["application"]["behavior"] == "not_run"
    assert clean["findings"] == []
    assert clean["review_queue"] == []
    assert clean["routes"] == [
        {"method": "GET", "path": "/admin/report", "auth": "required", "guards": ["permission", "role"]},
    ]
    assert "niltest" not in clean and "design_changes" not in clean

    monkeypatch.setattr(app, "debug", True)
    baseline = tmp_path / "reviewed.json"
    document = json.loads(export_design(app, format="json", include_audit=False))
    document["endpoints"][0]["purpose"] = "Previously reviewed purpose"
    baseline.write_text(json.dumps(document), encoding="utf-8")
    checks = ["--baseline", str(baseline), "--niltest", f"{EXAMPLE}:run_authorization_cases"]
    assert main([*args, *checks, "--summary"]) == 1
    summary_output = capsys.readouterr().out
    summary = json.loads(summary_output)
    assert main([*args, *checks, "--json"]) == 1
    full_output = capsys.readouterr().out
    full = json.loads(full_output)
    assert summary["application"]["structure_passed"] is False
    assert summary["application"]["behavior"] == "passed"
    assert summary["niltest"] == {"passed_cases": 4, "failed_cases": 0, "problem_count": 0}
    assert summary["findings"] == [
        {key: finding[key] for key in ("rule", "location", "certainty")}
        for finding in full["findings"]
    ]
    assert summary["design_changes"] == [
        {"method": "GET", "path": "/admin/report", "kind": "changed", "fields": ["purpose"]},
    ]
    assert summary["review_queue"] == [{
        "method": "GET", "path": "/admin/report", "priority": "medium",
        "reason": "design_changed", "next_action": "review_design_change",
    }]
    assert len(summary_output) < len(full_output)

    with pytest.raises(SystemExit) as error:
        main([*args, "--summary", "--context", "GET", "/admin/report"])
    assert error.value.code == 2


def test_pytest_plugin_runs_audit_as_an_item(tmp_path):
    root = Path(__file__).resolve().parents[1]
    command = [
        sys.executable, "-m", "pytest", "-p", "fasty_safety.pytest_plugin",
        "--rootdir", str(tmp_path), "-q",
        "-W", "ignore:The anyio.abc.BlockingPortal alias is deprecated:DeprecationWarning",
    ]
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(filter(None, (str(root / "src"), str(root), os.getenv("PYTHONPATH")))),
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "NILTEST_MODE": "test", "PYTHONUTF8": "1",
    }
    baseline = tmp_path / "baseline.json"
    export_design(app, format="json", output=baseline, include_audit=False)
    reviewed = [*command, "--fasty-safety-baseline", str(baseline)]
    success = subprocess.run(
        [*reviewed, "--fasty-safety-app", f"{EXAMPLE}:app",
         "--fasty-safety-config", f"{EXAMPLE}:CIConfig",
         "--fasty-safety-niltest", f"{EXAMPLE}:run_authorization_cases"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=30,
    )
    assert success.returncode == 0, success.stdout + success.stderr
    assert "1 passed" in success.stdout

    missing_runner = subprocess.run(
        [*reviewed, "--fasty-safety-app", f"{EXAMPLE}:app",
         "--fasty-safety-config", f"{EXAMPLE}:CIConfig", "--fasty-safety-lang", "en"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=30,
    )
    assert missing_runner.returncode == 1, missing_runner.stdout + missing_runner.stderr
    assert "Behavior tests are required" in missing_runner.stdout

    (tmp_path / "plain_app.py").write_text(
        "from fastapi import FastAPI\napp = FastAPI()\napp.get('/')(lambda: {})\n",
        encoding="utf-8",
    )
    failure = subprocess.run(
        [*command, "--fasty-safety-app", "plain_app:app"],
        cwd=tmp_path, env=env, capture_output=True, text=True, encoding="utf-8", check=False, timeout=30,
    )
    assert failure.returncode == 1, failure.stdout + failure.stderr
    assert "SEC008" in failure.stdout
