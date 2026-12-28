"""Opt-in collection of one Fasty Safety audit item."""

from pathlib import Path

import pytest

from ._audit_target import audit_target
from ._i18n import Language


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("fasty-safety")
    group.addoption("--fasty-safety-app", help="Audit a FastAPI application as module:attribute")
    group.addoption("--fasty-safety-design", help="Design module or module:attribute")
    group.addoption("--fasty-safety-config", help="Audit configuration as module:attribute")
    group.addoption("--fasty-safety-baseline", type=Path, help="Compare with a reviewed JSON design")
    group.addoption("--fasty-safety-lang", choices=list(Language), help="Audit language (default: configured or OS)")
    group.addoption(
        "--fasty-safety-niltest",
        help="NilTest runner as module:attribute for an explicit or registered design",
    )


def pytest_configure(config: pytest.Config) -> None:
    if not config.getoption("fasty_safety_app") and any(
        config.getoption(f"fasty_safety_{option}") for option in ("design", "config", "niltest", "lang", "baseline")
    ):
        raise pytest.UsageError("Fasty Safety options require --fasty-safety-app")


class _AuditItem(pytest.Item):
    def runtest(self) -> None:
        report = audit_target(
            self.config.getoption("fasty_safety_app"),
            design_target=self.config.getoption("fasty_safety_design"),
            config_target=self.config.getoption("fasty_safety_config"),
            baseline=self.config.getoption("fasty_safety_baseline"),
            niltest_target=self.config.getoption("fasty_safety_niltest"),
            language=self.config.getoption("fasty_safety_lang"),
        )
        if not report.passed:
            pytest.fail(report.summary(), pytrace=False)
        print(report.summary())


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(
    session: pytest.Session, config: pytest.Config, items: list[pytest.Item],
) -> None:
    if config.getoption("fasty_safety_app"):
        items.append(_AuditItem.from_parent(session, name="fasty-safety-audit"))
