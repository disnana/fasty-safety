import argparse
from contextlib import nullcontext, redirect_stdout
import json
from pathlib import Path
import sys
from . import inspect
from .inspection import compact_inspection
from ._audit_target import audit_target, load_app, load_config, load_design
from ._i18n import Language
from .export import _export_with_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fasty-safety",
        description="Inspect or audit a trusted FastAPI application via Python import.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="Print application metadata as JSON")
    inspect_parser.add_argument("app", help="FastAPI application as module:attribute")
    inspect_parser.add_argument("--compact", action="store_true", help="Reference a shared dependency catalog by index")
    export_parser = commands.add_parser("export", help="Export a Python draft or a declared design")
    export_parser.add_argument("app", help="FastAPI application as module:attribute")
    export_parser.add_argument("--format", choices=["python", "md", "json"], default="python")
    export_parser.add_argument("--design", help="Explicit design module or module:attribute for Markdown or JSON")
    export_parser.add_argument("--output", type=Path, help="New file path (default: standard output)")
    export_parser.add_argument("--config", help="Audit configuration class as module:attribute")
    export_parser.add_argument("--lang", choices=list(Language), help="Export language (default: configured or OS)")
    export_parser.add_argument("--no-audit", action="store_true", help="Omit the application audit")
    export_parser.add_argument("--check", action="store_true", help="Exit with status 1 if the audit has findings")
    audit_parser = commands.add_parser("audit", help="Check the application and optional design")
    audit_parser.add_argument("app", help="FastAPI application as module:attribute")
    audit_parser.add_argument("--design", help="Python design module or module:attribute")
    audit_parser.add_argument("--config", help="Configuration class as module:attribute")
    audit_parser.add_argument("--lang", choices=list(Language), help="Audit language (default: configured or OS)")
    audit_parser.add_argument(
        "--niltest", metavar="MODULE:RUNNER",
        help="Run a NilTest runner against an explicit or registered design",
    )
    audit_parser.add_argument("--json", action="store_true", help="Print the audit report as JSON")
    audit_parser.add_argument("--verbose", action="store_true", help="Include full model changes in JSON details")
    audit_parser.add_argument("--baseline", type=Path, help="Fail on changes from a reviewed JSON design")
    detail = audit_parser.add_mutually_exclusive_group()
    detail.add_argument("--context", nargs=2, action="append", metavar=("METHOD", "PATH"),
                        help="Output route JSON while auditing the entire application. Repeat to select more routes")
    detail.add_argument("--summary", action="store_true",
                        help="Output a compact JSON index of routes, findings and design changes")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path.cwd()))
    try:
        if args.command == "inspect":
            with redirect_stdout(sys.stderr):
                app = load_app(args.app)
                data = compact_inspection(app) if args.compact else inspect(app).to_dict()
            print(json.dumps(data, separators=(",", ":")) if args.compact else json.dumps(data, indent=2))
            return 0
        if args.command == "export":
            if args.no_audit and args.check:
                export_parser.error("--check requires the application audit")
            with redirect_stdout(sys.stderr):
                source, export_report = _export_with_report(
                    load_app(args.app), output=args.output, format=args.format,
                    design=load_design(args.design) if args.design else None,
                    config=load_config(args.config),
                    language=Language(args.lang) if args.lang else None,
                    include_audit=not args.no_audit,
                )
            if args.output is None:
                print(source, end="")
            return 1 if args.check and export_report is not None and not export_report.passed else 0
        with redirect_stdout(sys.stderr) if args.json or args.context or args.summary else nullcontext():
            report = audit_target(
                args.app, design_target=args.design, config_target=args.config, baseline=args.baseline,
                route_keys=tuple((method.upper(), path) for method, path in (args.context or ())),
                include_route_index=args.summary, verbose=args.verbose,
                niltest_target=args.niltest, language=Language(args.lang) if args.lang else None,
            )
        if args.summary:
            print(json.dumps(report.summary_data(), separators=(",", ":"), ensure_ascii=False))
        elif args.json or args.context:
            data_out = report.context_data() if args.context else report.to_dict()
            print(json.dumps(data_out, indent=2, ensure_ascii=False))
        else:
            print(report.summary())
        return 0 if report.passed else 1
    except (ImportError, AttributeError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    finally:
        sys.path.pop(0)
