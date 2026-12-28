import argparse
from contextlib import nullcontext, redirect_stdout
import json
from pathlib import Path
import sys
from . import export_design, inspect
from ._audit_target import audit_target, load_app
from ._i18n import Language


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fasty-safety",
        description="Inspect or audit a trusted FastAPI application via Python import.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="Print application metadata as JSON")
    inspect_parser.add_argument("app", help="FastAPI application as module:attribute")
    export_parser = commands.add_parser("export", help="Generate a Python design draft")
    export_parser.add_argument("app", help="FastAPI application as module:attribute")
    export_parser.add_argument("--output", type=Path, help="New file path (default: standard output)")
    audit_parser = commands.add_parser("audit", help="Check the application and optional design")
    audit_parser.add_argument("app", help="FastAPI application as module:attribute")
    audit_parser.add_argument("--design", help="Python design module or module:attribute")
    audit_parser.add_argument("--config", help="Configuration class as module:attribute")
    audit_parser.add_argument("--lang", choices=list(Language), help="Audit language (default: configured or OS)")
    audit_parser.add_argument(
        "--niltest", metavar="MODULE:RUNNER",
        help="Run NilTest authorization coverage with a runner that accepts the app (requires --design)",
    )
    audit_parser.add_argument("--json", action="store_true", help="Print the audit report as JSON")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(Path.cwd()))
    try:
        if args.command == "inspect":
            with redirect_stdout(sys.stderr):
                data = inspect(load_app(args.app)).to_dict()
            print(json.dumps(data, indent=2))
            return 0
        if args.command == "export":
            with redirect_stdout(sys.stderr):
                source = export_design(load_app(args.app), output=args.output)
            if args.output is None:
                print(source, end="")
            return 0
        with redirect_stdout(sys.stderr) if args.json else nullcontext():
            report = audit_target(
                args.app, design_target=args.design, config_target=args.config,
                niltest_target=args.niltest, language=Language(args.lang) if args.lang else None,
            )
        if args.json:
            print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
        else:
            print(report.summary())
        return 0 if report.passed else 1
    except (ImportError, AttributeError, ValueError, TypeError, OSError) as error:
        parser.exit(2, f"{parser.prog}: {error}\n")
    finally:
        sys.path.pop(0)
