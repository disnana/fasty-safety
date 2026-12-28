from dataclasses import dataclass
from importlib import import_module
from types import ModuleType
from typing import TypedDict, cast

from fastapi import FastAPI

from ._i18n import Language, LanguageSetting, translate
from .audit import AuditData, AuditReport, audit
from .design import Config, Design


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

    @property
    def passed(self) -> bool:
        return not self.problems

    def to_dict(self) -> NilTestAuditData:
        return {
            "passed": self.passed, "passed_cases": self.passed_cases,
            "failed_cases": self.failed_cases, "problems": self.problems,
        }


class TargetAuditData(AuditData, total=False):
    niltest: NilTestAuditData


@dataclass(frozen=True)
class TargetAudit:
    structure: AuditReport
    niltest: NilTestAudit | None = None

    @property
    def passed(self) -> bool:
        return self.structure.passed and (self.niltest is None or self.niltest.passed)

    def summary(self) -> str:
        text = self.structure.summary()
        if self.niltest is not None:
            text += "\n" + translate(
                self.structure.language, "NilTest: {passed} passed, {failed} failed.",
                passed=self.niltest.passed_cases, failed=self.niltest.failed_cases,
            )
            for problem in self.niltest.problems:
                text += f"\n  {problem}"
        return text

    def to_dict(self) -> TargetAuditData:
        data: TargetAuditData = {"passed": self.passed, "findings": self.structure.to_dict()["findings"]}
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


def audit_target(
    app_target: str, *, design_target: str | None = None,
    config_target: str | None = None, niltest_target: str | None = None,
    language: LanguageSetting | None = None,
) -> TargetAudit:
    if niltest_target is not None and design_target is None:
        raise ValueError("NilTest requires a design target")
    app = load_app(app_target)
    design = cast(Design, _load(design_target)) if design_target else None
    if design is not None and niltest_target is not None and not isinstance(design, (type, ModuleType)):
        design = tuple(design)
    config = _load(config_target, require_attr=True) if config_target else Config
    if not isinstance(config, type) or not issubclass(config, Config):
        raise TypeError("The config target must be a Config subclass")

    structure = audit(app, design=design, config=config, language=language)
    if niltest_target is None:
        return TargetAudit(structure)
    if design is None:
        raise TypeError("The design target must provide Endpoint declarations")
    return TargetAudit(structure, _run_niltest(app, design, niltest_target, structure.language))


def _run_niltest(app: FastAPI, design: Design, target: str, language: Language) -> NilTestAudit:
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
    result = runner(app)
    if not isinstance(result, RunResult):
        raise TypeError("The NilTest runner must return niltest.RunResult")
    try:
        assert_authorization_coverage(app, design=design, result=result, language=language)
    except AssertionError as error:
        problems = tuple(str(error).splitlines())
    else:
        problems = ()
    return NilTestAudit(result.passed, result.failed, problems)
