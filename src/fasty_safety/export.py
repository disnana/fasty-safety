from collections.abc import Iterable
from functools import partial
import json
from os import PathLike
from pathlib import Path
import re
from typing import Literal

from fastapi import FastAPI
from fastapi.routing import APIRoute

from ._design_document import DesignDocument, endpoint_document, render_markdown
from ._i18n import Language, LanguageSetting, resolve_language, translate
from ._registry import registered_design
from .audit import AuditReport, _audit_specs, audit
from .design import Config, Design, _METHODS, endpoint_specs
from .inspection import DependencyInfo, effective_routes, inspect, observed_models


def _design_json(document: DesignDocument) -> str:
    """Keep each endpoint on a single diffable line without changing schema v1."""
    def encode(value: object) -> str:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))

    lines = [f'  "{key}":{encode(value)}' for key, value in document.items() if key != "endpoints"]
    rows = ",\n".join("    " + encode(row) for row in document["endpoints"])
    lines.append('  "endpoints":[\n' + rows + '\n  ]')
    return "{\n" + ",\n".join(lines) + "\n}\n"


def _dependency_notes(
    dependencies: tuple[DependencyInfo, ...], *, depth: int = 0,
) -> Iterable[str]:
    for dependency in dependencies:
        yield (
            f"{'  ' * depth}{dependency.callable!r} "
            f"(use_cache={dependency.use_cache!r}, scope={dependency.scope!r}, "
            f"security_scopes={dependency.security_scopes!r})"
        )
        yield from _dependency_notes(dependency.dependencies, depth=depth + 1)


def _python_draft(app: FastAPI, language: Language) -> str:
    t = partial(translate, language)
    lines = [
        f"# {t('Generated draft from registered FastAPI routes.')}",
        f"# {t('Review authentication, authorization and purpose before using this design.')}",
        f"# {t('Observed references are comments to keep the design independent of the app.')}",
        "from fasty_safety import Auth, Endpoint",
    ]
    keys: set[tuple[str, str]] = set()
    names: set[str] = set()
    for route, registered in zip(inspect(app).routes, effective_routes(app), strict=True):
        if route.kind == "builtin":
            continue
        if not isinstance(registered, APIRoute) or route.path is None:
            note = t("Skipped {kind} at {path}.", kind=repr(route.kind), path=repr(route.path))
            lines.extend(("", f"# {note}"))
            continue
        for method in route.methods:
            if method not in _METHODS:
                note = t("Unsupported method {method} at {path}.", method=repr(method), path=repr(route.path))
                lines.extend(("", f"# {note}"))
                continue
            key = (method, route.path)
            if key in keys:
                note = t("Duplicate route {method} at {path}; review route order.",
                         method=repr(method), path=repr(route.path))
                lines.extend(("", f"# {note}"))
                continue
            keys.add(key)
            parts = re.findall(r"[A-Za-z0-9]+", route.path)
            base = method.title() + ("".join(part.title() for part in parts) or "Root")
            name, suffix = base, 2
            while name in names:
                name = f"{base}{suffix}"
                suffix += 1
            names.add(name)
            lines.extend((
                "", "", f"class {name}(Endpoint, method={method!r}, path={route.path!r}):",
                "    auth = Auth.UNDEFINED",
            ))
            if route.status_code is not None:
                lines.append(f"    status_code = {route.status_code!r}")
            if route.deprecated:
                lines.append("    deprecated = True")
            if route.handler is not None:
                lines.append(f"    # {t('Observed handler')}: {route.handler!r}")
            if route.request_models:
                lines.append(f"    # {t('Observed request models')}: {route.request_models!r}")
            if route.response_model is not None:
                lines.append(f"    # {t('Observed response model')}: {route.response_model!r}")
            if route.dependencies:
                lines.append(f"    # {t('Observed dependency graph')}:")
                lines.extend(f"    #   {note}" for note in _dependency_notes(route.dependencies))

    return "\n".join(lines) + "\n"


def export_design(
    app: FastAPI, *,
    output: str | PathLike[str] | None = None,
    format: Literal["python", "md", "json"] = "python",
    design: Design | None = None,
    config: type[Config] = Config,
    language: LanguageSetting | None = None,
    include_audit: bool = True,
) -> str:
    """Draft Python from observed routes or document a declared design."""
    source, _ = _export_with_report(
        app, output=output, format=format, design=design, config=config,
        language=language, include_audit=include_audit,
    )
    return source


def _export_with_report(
    app: FastAPI, *,
    output: str | PathLike[str] | None,
    format: Literal["python", "md", "json"],
    design: Design | None,
    config: type[Config],
    language: LanguageSetting | None,
    include_audit: bool,
) -> tuple[str, AuditReport | None]:
    if not isinstance(app, FastAPI):
        raise TypeError("Expected a FastAPI application")
    resolved_language = resolve_language(config.language if language is None else language)
    report = None
    if format == "python":
        if design is not None:
            raise ValueError("Specify a design only with Markdown or JSON export")
        source = _python_draft(app, resolved_language)
        if include_audit:
            report = audit(app, config=config, language=resolved_language)
            source += f"\n# {translate(resolved_language, 'Application audit')}\n"
            behavior = translate(resolved_language, "Behavior tests: {status}", status=translate(resolved_language, "Not run"))
            source += f"# {behavior}\n"
            source += "".join(f"# {line}\n" for line in report.summary().splitlines())
    elif format in ("md", "json"):
        document_source = "explicit" if design is not None else "registered"
        if design is None:
            design = registered_design(app)
        if design is None:
            raise ValueError("Markdown and JSON export require an explicit or registered design")
        specs = endpoint_specs(design)
        document: DesignDocument = {
            "schema_version": 1,
            "source": document_source,
            "endpoints": [endpoint_document(spec) for spec in specs.values()],
        }
        models = observed_models(app)
        for entry in document["endpoints"]:
            entry["observed_models"] = models.get((entry["method"], entry["path"]), [])
        if include_audit:
            report = _audit_specs(app, specs, config, resolved_language)
            document["audit"] = {**report.to_dict(), "structure_passed": report.passed, "behavior": "not_run"}
        source = render_markdown(document, resolved_language, report) if format == "md" else _design_json(document)
    else:
        raise ValueError(f"Unsupported design format: {format!r}")
    if output is not None:
        with Path(output).open("x", encoding="utf-8", newline="\n") as file:
            file.write(source)
    return source, report
