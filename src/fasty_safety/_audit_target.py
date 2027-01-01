from collections import Counter
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from types import ModuleType
from typing import Literal, NotRequired, TypedDict, cast

from fastapi import FastAPI
from fastapi.routing import APIRoute
from starlette.routing import BaseRoute

from ._baseline import DesignChange, TestTask, _compare_specs
from ._concurrent_evidence import ConcurrentUpdateReview, review_concurrent_updates
from ._design_document import DependencySource, EndpointDeclaration, GuardScenario, dependency_sources, endpoint_document, guard_scenarios
from ._evidence import AuthorizationEvidence, GuardIndex, capture_authorization_evidence, condition_id, guard_id
from ._i18n import Language, LanguageSetting, translate
from ._registry import registered_design
from ._source_locations import SourceLocation, source_location
from .audit import AuditData, AuditReport, FindingData, _audit_specs
from .authorization import _owner_requirement, _permission_requirement, _role_requirement
from .design import Auth, AuthorizationOutcome, Config, Design, EndpointSpecs, endpoint_specs
from .inspection import RouteData, _inspect, _name, dependency_nodes, effective_routes


class NilTestAuditData(TypedDict):
    passed: bool
    passed_cases: int
    failed_cases: int
    problems: tuple[str, ...]


@dataclass(frozen=True)
class NilTestAudit:
    passed_cases: int
    failed_cases: int
    problems: tuple[str, ...]
    case_statuses: dict[str, list[str]]
    case_evidence: dict[str, list[AuthorizationEvidence]]

    @property
    def passed(self) -> bool:
        return not self.problems

    def to_dict(self) -> NilTestAuditData:
        return {
            "passed": self.passed, "passed_cases": self.passed_cases,
            "failed_cases": self.failed_cases, "problems": self.problems,
        }


class CaseReview(TypedDict):
    missing: list[str]
    repeated: list[str]
    not_passed: list[str]


class SuggestionReview(GuardScenario):
    status: Literal["denial_verified", "request_rejected", "unverified", "ambiguous"]
    case_names: list[str]
    request_rejection_case_names: list[str]


class GuardReview(GuardScenario):
    guard_id: str
    condition_id: str
    status: Literal["denial_verified", "unverified"]
    case_names: list[str]


class GuardEvidenceProblem(TypedDict):
    method: str
    path: str
    condition_id: str
    reason: Literal["niltest_not_run", "missing_matching_guard_denial"]


class GuardEvidenceReview(TypedDict):
    passed: bool
    required_count: int
    verified_count: int
    problems: list[GuardEvidenceProblem]
    reason: NotRequired[Literal["missing_design"]]


class DependencyLocation(TypedDict):
    callable: str
    source: SourceLocation | None


class RegisteredRouteLocations(TypedDict):
    order: int
    handler: SourceLocation | None
    dependencies: list[DependencyLocation]


class RouteLocations(TypedDict):
    design: SourceLocation | None
    registered: list[RegisteredRouteLocations]


class RouteContext(TypedDict):
    method: str
    path: str
    declaration: EndpointDeclaration | None
    locations: RouteLocations
    dependency_sources: list[DependencySource]
    routes: tuple[RouteData, ...]
    case_statuses: dict[str, list[str]] | None
    case_review: CaseReview | None
    case_evidence: dict[str, list[AuthorizationEvidence]] | None
    suggestion_review: list[SuggestionReview]
    guard_review: list[GuardReview]


class SummaryRoute(TypedDict):
    method: str
    path: str
    auth: Auth | None
    guards: list[str]


def _review_cases(statuses: dict[str, list[str]]) -> CaseReview:
    review: CaseReview = {"missing": [], "repeated": [], "not_passed": []}
    for name, results in statuses.items():
        if not results:
            review["missing"].append(name)
        elif len(results) > 1:
            review["repeated"].append(name)
        elif results[0] != "passed":
            review["not_passed"].append(name)
    return review


def _review_guards(
    method: str, path: str, declaration: EndpointDeclaration,
    statuses: dict[str, list[str]], evidence: dict[str, list[AuthorizationEvidence]],
) -> list[GuardReview]:
    cases: dict[tuple[str, str], set[str]] = {}
    for name, observations in evidence.items():
        if statuses.get(name) != ["passed"]:
            continue
        for observation in observations:
            for decision in observation.get("guard_decisions", []):
                if (
                    (decision["method"], decision["path"]) == (method, path)
                    and decision["condition"] == observation["condition"]
                    and decision["status_code"] in (401, 403)
                    and observation["http_statuses"] == (decision["status_code"],)
                ):
                    cases.setdefault((decision["guard_id"], decision["condition"]), set()).add(name)
    reviews: list[GuardReview] = []
    for position, check in enumerate(declaration["checks"]):
        identifier = guard_id(position)
        for scenario in guard_scenarios([check]):
            names = sorted(cases.get((identifier, scenario["condition"]), ()))
            reviews.append({
                **scenario, "guard_id": identifier, "case_names": names,
                "condition_id": condition_id(identifier, scenario["condition"]),
                "status": "denial_verified" if names else "unverified",
            })
    return reviews


def _review_required_guard_evidence(
    specs: EndpointSpecs | None, run: NilTestAudit | None,
) -> GuardEvidenceReview:
    problems: list[GuardEvidenceProblem] = []
    verified_count = 0
    for (method, path), spec in sorted((specs or {}).items()):
        if not spec.checks:
            continue
        names = spec.required_authorization_cases()
        evidence = {name: run.case_evidence[name] for name in names if run and name in run.case_evidence}
        reviews = _review_guards(method, path, endpoint_document(spec), run.case_statuses if run else {}, evidence)
        for review in reviews:
            if review["status"] == "denial_verified":
                verified_count += 1
            else:
                problems.append({
                    "method": method, "path": path, "condition_id": review["condition_id"],
                    "reason": "missing_matching_guard_denial" if run is not None else "niltest_not_run",
                })
    result: GuardEvidenceReview = {
        "passed": specs is not None and not problems, "problems": problems,
        "required_count": len(problems) + verified_count, "verified_count": verified_count,
    }
    if specs is None:
        result["reason"] = "missing_design"
    return result


def _review_suggestions(
    suggestions: list[GuardScenario],
    statuses: dict[str, list[str]],
    evidence: dict[str, list[AuthorizationEvidence]],
) -> list[SuggestionReview]:
    counts = Counter(item["condition"] for item in suggestions)
    matching: dict[str, dict[str, set[int]]] = {}
    for name, observations in evidence.items():
        if statuses.get(name) != ["passed"]:
            continue
        for observation in observations:
            condition_statuses = matching.setdefault(observation["condition"], {})
            condition_statuses.setdefault(name, set()).update(observation["http_statuses"])

    reviews: list[SuggestionReview] = []
    for item in suggestions:
        condition = item["condition"]
        cases = matching.get(condition, {})
        status: Literal["denial_verified", "request_rejected", "unverified", "ambiguous"] = "unverified"
        names: list[str] = []
        request_rejections: list[str] = []
        if cases and counts[condition] > 1:
            status = "ambiguous"
        elif cases:
            request_rejections = [name for name, codes in cases.items() if codes == {422}]
            denial_cases = {name: codes for name, codes in cases.items() if codes != {422}}
            names = list(denial_cases)
            if denial_cases and all(codes <= {401, 403} for codes in denial_cases.values()):
                status = "denial_verified"
            elif not denial_cases:
                status = "request_rejected"
                names = request_rejections
        reviews.append({
            "condition": condition, "requirement": item["requirement"], "expected": item["expected"],
            "status": status, "case_names": names, "request_rejection_case_names": request_rejections,
        })
    return reviews


StateReason = Literal["missing_comparison", "state_changed", "unverified_denial", "ambiguous_denial"]


class StateProblem(TypedDict):
    method: str
    path: str
    condition: str
    case_name: str | None
    reason: StateReason


class StateReview(TypedDict):
    required: bool
    passed: bool
    checked_count: int
    problems: list[StateProblem]


def _comparison_problem(
    unchanged: bool | None, codes: set[int], *, shared: bool, passed: bool,
) -> StateReason | None:
    if unchanged is False:
        return "state_changed"
    if shared:
        return "ambiguous_denial"
    if not passed or not codes <= {401, 403, 422}:
        return "unverified_denial"
    if unchanged is None:
        return "missing_comparison"
    return None


def _review_denial_state(specs: EndpointSpecs, run: NilTestAudit | None) -> StateReview:
    """Evaluate the complete design, independently of the selected output routes."""
    problems: list[StateProblem] = []
    checked = 0
    statuses = run.case_statuses if run else {}
    uses = Counter(name for spec in specs.values() for name in spec.required_authorization_cases())
    for (method, path), spec in specs.items():
        names = spec.required_authorization_cases()
        evidence = {name: run.case_evidence[name] for name in names if run and name in run.case_evidence}
        suggestions = endpoint_document(spec).get("suggested_cases", []) if spec.checks else []
        for review in _review_suggestions(suggestions, statuses, evidence):
            if review["status"] != "denial_verified":
                problems.append({
                    "method": method, "path": path, "condition": review["condition"], "case_name": None,
                    "reason": "ambiguous_denial" if review["status"] == "ambiguous" else "unverified_denial",
                })

        # Explicit outcomes need their own denial even when another case covers the guard.
        anonymous = spec.authorization_case_name(AuthorizationOutcome.ANONYMOUS)
        forbidden = spec.authorization_case_name(AuthorizationOutcome.FORBIDDEN)
        for name in names:
            verified = False
            unique_pass = statuses.get(name) == ["passed"] and uses[name] == 1
            for observation in evidence.get(name, []):
                codes = set(observation["http_statuses"])
                condition = observation["condition"]
                # A concurrent success and denial share a write, so compare only isolated denials.
                if not codes.intersection({401, 403, 422}):
                    continue
                if ("batch" in observation and observation["batch"]["concurrent"]) or (
                    condition == "concurrent" and any(200 <= code < 300 for code in codes)
                ):
                    continue
                if unique_pass and codes <= {401, 403}:
                    if name == anonymous and condition == "anonymous":
                        verified = True
                    if name == forbidden and condition in {
                        "forbidden", "different_role", "missing_permission", "different_owner",
                        "missing_owner", "missing_actor", "different_session",
                    }:
                        verified = True
                reason = _comparison_problem(
                    observation.get("state_unchanged"), codes, shared=uses[name] > 1, passed=unique_pass,
                )
                if reason is None:
                    checked += 1
                    continue
                problems.append({
                    "method": method, "path": path, "condition": condition, "case_name": name,
                    "reason": reason,
                })
            if name in (anonymous, forbidden) and not verified:
                problems.append({
                    "method": method, "path": path, "condition": "anonymous" if name == anonymous else "forbidden",
                    "case_name": name, "reason": "unverified_denial",
                })
    return {"required": True, "passed": run is not None and not problems,
            "checked_count": checked, "problems": problems}


def _link_test_gaps(
    changes: list[DesignChange], specs: EndpointSpecs, run: NilTestAudit | None, state: StateReview | None,
) -> None:
    """Attach only outstanding work to changed routes. Never change the audit verdict."""
    problems: dict[tuple[str, str], list[StateProblem]] = {}
    if state:
        for issue in state["problems"]:
            problems.setdefault((issue["method"], issue["path"]), []).append(issue)
    for change in changes:
        key = change["method"], change["path"]
        if change["kind"] == "removed" or (
            change["kind"] == "changed" and set(change["fields"]) <= {"purpose", "description"}
        ):
            continue
        spec = specs[key]
        tasks: list[TestTask] = []
        names = spec.required_authorization_cases()
        statuses = {name: run.case_statuses.get(name, []) if run else [] for name in names}
        for name, results in statuses.items():
            if results == ["passed"]:
                continue
            reason = "not_run" if run is None else "missing"
            if results:
                reason = "repeated" if len(results) > 1 else "not_passed"
            tasks.append({"case_name": name, "condition": None, "reason": reason})
        if run:
            evidence = {name: run.case_evidence[name] for name in names if name in run.case_evidence}
            for issue in problems.get(key, []):
                tasks.append({"condition": issue["condition"], "case_name": issue["case_name"],
                              "reason": issue["reason"]})
            if state is None and spec.checks:
                suggestions = endpoint_document(spec).get("suggested_cases", [])
                for review in _review_suggestions(suggestions, statuses, evidence):
                    if review["status"] != "denial_verified":
                        tasks.append({"case_name": None, "condition": review["condition"], "reason": review["status"]})
        if tasks:
            change["next_tests"] = tasks


def _display_delta(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return ", ".join(value) or "[]"
    return str(value)


class ReviewQueueItem(TypedDict):
    method: str
    path: str
    priority: Literal["high", "medium"]
    reason: str
    next_action: str


class TargetAuditData(AuditData):
    reasons: NotRequired[list[str]]
    state_review: NotRequired[StateReview]
    guard_evidence_review: NotRequired[GuardEvidenceReview]
    concurrent_update_review: NotRequired[ConcurrentUpdateReview]
    design_changes: NotRequired[list[DesignChange]]
    structure_passed: bool
    behavior: Literal["not_run", "passed", "failed"]
    behavior_required: NotRequired[bool]
    niltest: NotRequired[NilTestAuditData]


@dataclass(frozen=True)
class TargetAudit:
    structure: AuditReport
    niltest: NilTestAudit | None = None
    behavior_required: bool = False
    design_changes: list[DesignChange] | None = None
    contexts: tuple[RouteContext, ...] = ()
    routes: tuple[SummaryRoute, ...] = ()
    state_review: StateReview | None = None
    guard_evidence_review: GuardEvidenceReview | None = None
    concurrent_update_review: ConcurrentUpdateReview | None = None

    def _application_data(self) -> dict[str, object]:
        return {
            "passed": self.passed,
            **({"reasons": self.reasons} if not self.passed else {}),
            "structure_passed": self.structure.passed,
            "behavior": self.behavior,
            "behavior_required": self.behavior_required,
            **({"state_review": self.state_review} if self.state_review is not None else {}),
            **({"guard_evidence_review": self.guard_evidence_review} if self.guard_evidence_review is not None else {}),
            **({"concurrent_update_review": self.concurrent_update_review}
               if self.concurrent_update_review is not None else {}),
            "finding_count": len(self.structure.findings),
            "change_count": len(self.design_changes) if self.design_changes is not None else None,
        }

    def _review_queue(self) -> list[ReviewQueueItem]:
        # Keep one entry per route. The first applicable reason directs the next step.
        items: dict[tuple[str, str], ReviewQueueItem] = {}
        changes = self.design_changes or []

        def add(
            method: str, path: str, priority: Literal["high", "medium"], reason: str, next_action: str,
        ) -> None:
            items.setdefault((method, path), {
                "method": method, "path": path, "priority": priority,
                "reason": reason, "next_action": next_action,
            })

        if self.structure.findings:
            route_keys = {
                f"{item['method']} {item['path']}": (item["method"], item["path"])
                for item in (*self.routes, *changes)
            }
            for finding in self.structure.findings:
                key = route_keys.get(finding.location)
                if key is not None:
                    add(*key, "high", "route_finding", "review_findings")
        if self.guard_evidence_review is not None:
            for guard in self.guard_evidence_review["problems"]:
                action = "run_niltest" if guard["reason"] == "niltest_not_run" else "verify_guard_denial"
                add(guard["method"], guard["path"], "high", guard["reason"], action)
        if self.concurrent_update_review is not None:
            for problem in self.concurrent_update_review["problems"]:
                if "method" in problem and "path" in problem:
                    action = "run_niltest" if problem["reason"] == "niltest_not_run" else "verify_concurrent_update"
                    add(problem["method"], problem["path"], "high", problem["reason"], action)
        if self.state_review is not None:
            for state in self.state_review["problems"]:
                add(state["method"], state["path"], "high", "denial_state_problem", "review_denial_state")
        for change in changes:
            method, path = change["method"], change["path"]
            if change.get("access_changes"):
                add(method, path, "high", "access_changed", "review_access_change")
            elif change.get("next_tests"):
                add(method, path, "medium", "pending_route_tests", "review_next_tests")
            else:
                add(method, path, "medium", "design_changed", "review_design_change")
        return sorted(items.values(), key=lambda item: (item["priority"], item["method"], item["path"]))

    def summary_data(self) -> dict[str, object]:
        """Index audit findings and design changes without their detailed payloads."""
        data: dict[str, object] = {
            "schema_version": 1,
            "application": self._application_data(),
            "routes": self.routes,
            "review_queue": self._review_queue(),
            "findings": [
                {"rule": finding.rule, "location": finding.location, "certainty": finding.certainty}
                for finding in self.structure.findings
            ],
        }
        if self.design_changes is not None:
            data["design_changes"] = [
                {"method": item["method"], "path": item["path"], "kind": item["kind"],
                 "fields": item["fields"], **({"model_delta": item["model_delta"]} if "model_delta" in item else {}),
                 **({"next_tests": item["next_tests"]} if "next_tests" in item else {})}
                for item in self.design_changes
            ]
        if self.niltest is not None:
            data["niltest"] = {
                "passed_cases": self.niltest.passed_cases, "failed_cases": self.niltest.failed_cases,
                "problem_count": len(self.niltest.problems),
            }
        return data

    def context_data(self) -> dict[str, object]:
        """Scope the details while preserving the whole-application verdict."""
        assert self.contexts
        findings: dict[str, list[FindingData]] = {
            f"{context['method']} {context['path']}": [] for context in self.contexts
        }
        for finding in self.structure.findings:
            if finding.location in findings:
                findings[finding.location].append(finding.to_dict())
        changes: dict[tuple[str, str], list[DesignChange]] = {
            (context["method"], context["path"]): [] for context in self.contexts
        }
        for item in self.design_changes or ():
            key = item["method"], item["path"]
            if key in changes:
                changes[key].append(item)
        entries: list[dict[str, object]] = []
        for context in self.contexts:
            method, path = context["method"], context["path"]
            entry: dict[str, object] = {"context": context, "findings": findings[f"{method} {path}"]}
            if self.design_changes is not None:
                entry["design_changes"] = changes[method, path]
            entries.append(entry)
        envelope: dict[str, object] = {
            "schema_version": 1,
            "application": self._application_data(),
        }
        if len(entries) == 1:
            return envelope | entries[0]
        return envelope | {"route_contexts": entries}

    @property
    def reasons(self) -> list[str]:
        reasons = []
        if not self.structure.passed:
            reasons.append("structure_failed")
        if self.design_changes:
            reasons.append("design_changed")
        if self.niltest is None:
            if self.behavior_required:
                reasons.append("behavior_not_run")
        else:
            if not self.niltest.passed:
                reasons.append("behavior_failed")
            if self.state_review is not None and not self.state_review["passed"]:
                reasons.append("state_review_failed")
        if self.guard_evidence_review is not None and not self.guard_evidence_review["passed"]:
            reasons.append("guard_evidence_failed")
        if self.concurrent_update_review is not None and not self.concurrent_update_review["passed"]:
            reasons.append("concurrent_update_evidence_failed")
        return reasons

    @property
    def passed(self) -> bool:
        return not self.reasons

    @property
    def behavior(self) -> Literal["not_run", "passed", "failed"]:
        if self.niltest is None:
            return "not_run"
        return "passed" if self.niltest.passed else "failed"

    def summary(self) -> str:
        language = self.structure.language
        states = {"not_run": "Not run", "passed": "Passed", "failed": "Failed"}
        structure = translate(language, "Passed" if self.structure.passed else "Failed")
        behavior = translate(language, states[self.behavior])
        text = (
            translate(language, "Structural audit: {status}", status=structure)
            + "\n" + translate(language, "Behavior tests: {status}", status=behavior)
            + "\n\n" + self.structure.summary()
        )
        if self.design_changes is not None:
            text += "\n" + translate(language, "Design changes: {count}", count=len(self.design_changes))
            for change in self.design_changes:
                label = translate(language, change["kind"])
                text += f"\n  [{label}] {change['method']} {change['path']}"
                if change["fields"]:
                    text += " — " + ", ".join(change["fields"])
                for delta in change.get("model_delta", []):
                    text += f"\n    {delta['field']}: {_display_delta(delta['before'])} → {_display_delta(delta['after'])}"
                    if delta.get("fields_equal"):
                        text += " " + translate(language, "(same recorded fields)")
                if "access_changes" in change:
                    text += "\n    " + translate(language, "Review access changes: {fields}",
                                                 fields=", ".join(change["access_changes"]))
                    auth = change["access_changes"].get("auth")
                    if auth:
                        text += f" ({auth['before']} → {auth['after']})"
        if self.state_review is not None:
            status = translate(language, "Passed" if self.state_review["passed"] else "Failed")
            text += "\n" + translate(language, "Denial state checks: {status}", status=status)
            for issue in self.state_review["problems"]:
                text += f"\n  {issue['method']} {issue['path']} [{issue['condition']}] "
                text += translate(language, issue["reason"])
        if self.guard_evidence_review is not None:
            review = self.guard_evidence_review
            text += "\n" + translate(
                language, "Guard evidence: {verified}/{required} verified",
                verified=review["verified_count"], required=review["required_count"],
            )
            if "reason" in review:
                text += "\n  " + translate(language, review["reason"])
            for guard_issue in review["problems"]:
                text += f"\n  {guard_issue['method']} {guard_issue['path']} [{guard_issue['condition_id']}] "
                text += translate(language, guard_issue["reason"])
        if self.concurrent_update_review is not None:
            concurrent_review = self.concurrent_update_review
            text += "\n" + translate(
                language, "Concurrent update evidence: {verified}/{required} verified",
                verified=concurrent_review["verified_count"], required=concurrent_review["required_count"],
            )
            for concurrent_problem in concurrent_review["problems"]:
                text += f"\n  {concurrent_problem['case_name']} — "
                text += translate(language, concurrent_problem["reason"])
        if self.behavior_required and self.niltest is None:
            text += "\n" + translate(language, "Behavior tests are required. Provide a NilTest runner.")
        if self.niltest is not None:
            text += "\n" + translate(
                self.structure.language, "NilTest: {passed} passed, {failed} failed.",
                passed=self.niltest.passed_cases, failed=self.niltest.failed_cases,
            )
            for problem in self.niltest.problems:
                text += f"\n  {problem}"
        return text

    def to_dict(self) -> TargetAuditData:
        data: TargetAuditData = {
            "passed": self.passed,
            "structure_passed": self.structure.passed,
            "behavior": self.behavior,
            "findings": self.structure.to_dict()["findings"],
        }
        if self.reasons:
            data["reasons"] = self.reasons
        if self.design_changes is not None:
            data["design_changes"] = self.design_changes
        if self.state_review is not None:
            data["state_review"] = self.state_review
        if self.guard_evidence_review is not None:
            data["guard_evidence_review"] = self.guard_evidence_review
        if self.concurrent_update_review is not None:
            data["concurrent_update_review"] = self.concurrent_update_review
        if self.behavior_required:
            data["behavior_required"] = True
        if self.niltest is not None:
            data["niltest"] = self.niltest.to_dict()
        return data


def _load(target: str, *, require_attr: bool = False) -> object:
    module, separator, attr = target.partition(":")
    if not module or (separator and not attr) or (require_attr and not separator):
        raise ValueError(f"Invalid import target: {target!r}. Use module:attribute.")
    value: object = import_module(module)
    if separator:
        for name in attr.split("."):
            value = getattr(value, name)
    return value


def load_app(target: str) -> FastAPI:
    app = _load(target, require_attr=True)
    if not isinstance(app, FastAPI):
        raise TypeError("The app target must be a FastAPI application")
    return app


def load_design(target: str) -> Design:
    design = _load(target)
    if design is None:
        raise TypeError("The design target must provide Endpoint declarations")
    return cast(Design, design)


def load_config(target: str | None) -> type[Config]:
    config = _load(target, require_attr=True) if target is not None else Config
    if not isinstance(config, type) or not issubclass(config, Config):
        raise TypeError("The config target must be a Config subclass")
    return config


def _registered_locations(order: int, route: BaseRoute, root: Path) -> RegisteredRouteLocations:
    dependencies: list[DependencyLocation] = []
    if isinstance(route, APIRoute):
        seen: set[int] = set()
        for node in dependency_nodes(route.dependant):
            call = node.call
            if call is not None and id(call) not in seen:
                seen.add(id(call))
                dependencies.append({"callable": _name(call), "source": source_location(call, root)})
    return {
        "order": order,
        "handler": source_location(getattr(route, "endpoint", None), root),
        "dependencies": dependencies,
    }


def _route_contexts(
    app: FastAPI, specs: EndpointSpecs, route_keys: tuple[tuple[str, str], ...],
    changes: list[DesignChange] | None,
) -> tuple[RouteContext, ...]:
    if not route_keys:
        return ()
    routes_by_key: dict[tuple[str, str], list[RouteData]] = {key: [] for key in route_keys}
    matched: dict[int, BaseRoute] = {}
    inspected = _inspect(app, set(routes_by_key), matched_routes=matched)
    root = Path.cwd().resolve()
    locations = {order: _registered_locations(order, route, root) for order, route in matched.items()}
    for route in inspected.to_dict()["routes"]:
        path = route["path"]
        if path is not None:
            for method in route["methods"]:
                if (method, path) in routes_by_key:
                    routes_by_key[method, path].append(route)
    changed_keys = {(item["method"], item["path"]) for item in changes or ()}
    contexts: list[RouteContext] = []
    for (method, path), routes in routes_by_key.items():
        spec = specs.get((method, path))
        if not routes and spec is None and (method, path) not in changed_keys:
            raise ValueError(f"Unknown route: {method} {path}")
        declaration = endpoint_document(spec) if spec is not None else None
        contexts.append({
            "method": method, "path": path, "routes": tuple(routes),
            "case_statuses": None, "case_review": None, "case_evidence": None,
            "declaration": declaration,
            "locations": {
                "design": source_location(spec.declaration, root) if spec is not None else None,
                "registered": [locations[route["order"]] for route in routes],
            },
            "dependency_sources": dependency_sources(spec) if spec is not None else [],
            "guard_review": _review_guards(method, path, declaration, {}, {}) if declaration is not None else [],
            "suggestion_review": _review_suggestions(declaration.get("suggested_cases", []), {}, {})
            if declaration is not None else [],
        })
    return tuple(contexts)


def _guard_kind(dependency: object) -> str:
    if _role_requirement(dependency) is not None:
        return "role"
    if _permission_requirement(dependency) is not None:
        return "permission"
    if _owner_requirement(dependency) is not None:
        return "ownership"
    return "custom"


def _summary_routes(app: FastAPI, specs: EndpointSpecs) -> tuple[SummaryRoute, ...]:
    keys = {
        (method, route.path)
        for route in effective_routes(app) if isinstance(route, APIRoute)
        for method in route.methods or ()
    }
    entries: list[SummaryRoute] = []
    for method, path in sorted(keys):
        spec = specs.get((method, path))
        guards = sorted({_guard_kind(check.dependency) for check in spec.checks}) if spec else []
        entries.append({"method": method, "path": path, "auth": spec.declaration.auth if spec else None, "guards": guards})
    return tuple(entries)


def audit_target(
    app_target: str, *, design_target: str | None = None,
    config_target: str | None = None, niltest_target: str | None = None,
    language: LanguageSetting | None = None, baseline: Path | None = None,
    route_keys: tuple[tuple[str, str], ...] = (),
    include_route_index: bool = False, verbose: bool = False,
) -> TargetAudit:
    app = load_app(app_target)
    design: Design | None = registered_design(app)
    if design_target is not None:
        design = load_design(design_target)
    if niltest_target is not None and design is None:
        raise ValueError("NilTest requires an explicit design or a design recorded by register()")
    if design is not None and not isinstance(design, (type, ModuleType)):
        design = tuple(design)
    config = load_config(config_target)

    # Share one snapshot within this invocation. Re-read declarations on the next run.
    specs = endpoint_specs(design) if design is not None else {}
    changes = None
    if baseline is not None:
        if design is None:
            raise ValueError("Baseline comparison requires an explicit or registered design")
        changes = _compare_specs(app, specs, baseline)
        if not verbose:
            for change in changes:
                if change.get("model_delta"):
                    change.pop("model_changes", None)
    contexts = _route_contexts(app, specs, route_keys, changes)
    structure = _audit_specs(app, specs if design is not None else None, config, language)
    routes = _summary_routes(app, specs) if include_route_index else ()
    niltest = None
    if niltest_target is not None:
        assert design is not None
        niltest = _run_niltest(app, design, specs, niltest_target, structure.language)
        for context in contexts:
            declaration = context["declaration"]
            if declaration is None:
                continue
            statuses = {
                name: niltest.case_statuses.get(name, [])
                for name in declaration["required_authorization_cases"]
            }
            context["case_statuses"] = statuses
            context["case_review"] = _review_cases(statuses)
            evidence = {
                name: niltest.case_evidence[name]
                for name, results in statuses.items()
                if len(results) == 1 and name in niltest.case_evidence
            }
            context["case_evidence"] = evidence
            context["guard_review"] = _review_guards(
                context["method"], context["path"], declaration, statuses, evidence,
            )
            context["suggestion_review"] = _review_suggestions(
                declaration.get("suggested_cases", []), statuses, evidence,
            )
    state_review = _review_denial_state(specs, niltest) if config.require_unchanged_on_denial else None
    if changes and design is not None:
        _link_test_gaps(changes, specs, niltest, state_review)
    guard_review = (
        _review_required_guard_evidence(specs if design is not None else None, niltest)
        if config.require_guard_evidence else None
    )
    concurrent_review = (
        review_concurrent_updates(
            config.require_concurrent_update_evidence, specs,
            niltest.case_statuses if niltest else None, niltest.case_evidence if niltest else {},
        )
        if config.require_concurrent_update_evidence else None
    )
    behavior_required = (
        config.require_behavior_tests or config.require_unchanged_on_denial
        or (guard_review is not None and guard_review["required_count"] > 0)
        or concurrent_review is not None
    )
    return TargetAudit(
        structure, niltest, state_review=state_review, guard_evidence_review=guard_review,
        concurrent_update_review=concurrent_review,
        behavior_required=behavior_required, design_changes=changes, contexts=contexts, routes=routes,
    )


def _guard_index(specs: EndpointSpecs) -> GuardIndex:
    index: GuardIndex = {}
    for (method, path), spec in specs.items():
        counts = Counter(id(check.dependency) for check in (*spec.dependencies, *spec.checks))
        for position, check in enumerate(spec.checks):
            identity = id(check.dependency)
            if counts[identity] == 1:
                index[method, path, identity] = guard_id(position)
    return index


def _run_niltest(
    app: FastAPI, design: Design, specs: EndpointSpecs, target: str, language: Language,
) -> NilTestAudit:
    try:
        from niltest import RunResult
    except ModuleNotFoundError as error:
        if error.name != "niltest":
            raise
        raise ImportError("NilTest is required. Install fasty-safety[niltest].") from error
    from .niltest import assert_authorization_coverage

    runner = _load(target, require_attr=True)
    if not callable(runner):
        raise TypeError("The NilTest target must be a callable accepting the FastAPI app")
    with capture_authorization_evidence(app, _guard_index(specs)) as evidence:
        result = runner(app)
    if not isinstance(result, RunResult):
        raise TypeError("The NilTest runner must return niltest.RunResult")
    try:
        assert_authorization_coverage(app, design=design, result=result, language=language)
    except AssertionError as error:
        problems = tuple(str(error).splitlines())
    else:
        problems = ()
    statuses: dict[str, list[str]] = {}
    for scenario in result.scenarios:
        for case in scenario.cases:
            statuses.setdefault(case.name, []).append(case.status)
    return NilTestAudit(result.passed, result.failed, problems, statuses, evidence)
