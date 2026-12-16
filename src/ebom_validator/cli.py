"""Command-line interface: ``ebom-validator check bom.csv``."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from . import __version__
from .diff import compare_boms, render_diff_text
from .loaders import PRESETS, load
from .model import Severity
from .report import RENDERERS
from .rules import Config, list_rules
from .validator import validate


def _csv_set(value: Optional[str]):
    return {v.strip() for v in value.split(",") if v.strip()} if value else set()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ebom-validator",
        description="Lint engineering BOM exports (Teamcenter, Windchill, SAP, CSV/Excel/JSON) for integrity issues.",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command")

    c = sub.add_parser("check", help="Validate one or more BOM files.")
    c.add_argument("files", nargs="+", help="BOM files (.csv, .tsv, .json, .xlsx)")
    c.add_argument("--preset", default="auto", choices=["auto", *PRESETS],
                   help="Column-name preset for the export format (default: auto-detect).")
    c.add_argument("--sheet", help="Excel sheet name (default: first sheet).")
    c.add_argument("-f", "--format", default="text", choices=list(RENDERERS), help="Output format.")
    c.add_argument("-o", "--output", help="Write the report to this file instead of stdout.")
    c.add_argument("--fail-on", default="error", choices=["error", "warning", "info", "never"],
                   help="Exit with code 1 if an issue at or above this severity is found (default: error).")
    c.add_argument("--min-severity", default="info", choices=["error", "warning", "info"],
                   help="Hide issues below this severity in text, Markdown or HTML output.")
    c.add_argument("--disable", help="Comma-separated rule ids or names to skip, e.g. EBOM022,missing-name.")
    c.add_argument("--only", help="Comma-separated rule ids or names to run exclusively.")
    c.add_argument("--released-states", help="Comma-separated status names that count as released.")
    c.add_argument("--obsolete-states", help="Comma-separated status names that count as obsolete.")
    c.add_argument("--allowed-uoms", help="Comma-separated allowed units of measure, e.g. EA,KG,M.")

    d = sub.add_parser("diff", help="Compare two BOM exports.")
    d.add_argument("old", help="Original BOM file.")
    d.add_argument("new", help="Revised BOM file.")
    d.add_argument("-f", "--format", default="text", choices=("text", "json"), help="Output format.")

    sub.add_parser("rules", help="List all validation rules.")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "rules":
        for r in list_rules():
            needs = f"  (needs: {', '.join(sorted(r.requires))})" if r.requires else ""
            print(f"{r.id}  {r.severity.value:<7}  {r.name:<26} {r.summary}{needs}")
        return 0

    if args.command == "diff":
        try:
            result = compare_boms(load(args.old), load(args.new))
        except (OSError, ValueError, ImportError) as exc:
            print(f"ebom-validator: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(result, indent=2) if args.format == "json" else render_diff_text(result))
        return 0

    if args.command != "check":
        parser.print_help()
        return 2

    cfg = Config(disabled_rules=_csv_set(args.disable))
    if args.released_states:
        cfg.released_states = frozenset(s.lower() for s in _csv_set(args.released_states))
    if args.obsolete_states:
        cfg.obsolete_states = frozenset(s.lower() for s in _csv_set(args.obsolete_states))
    if args.allowed_uoms:
        cfg.allowed_uoms = frozenset(_csv_set(args.allowed_uoms))

    render = RENDERERS[args.format]
    min_sev = Severity[args.min_severity.upper()]
    reports, failed = [], False
    for path in args.files:
        try:
            bom = load(path, preset=args.preset, sheet=args.sheet)
        except (OSError, ValueError, ImportError) as exc:
            print(f"ebom-validator: {path}: {exc}", file=sys.stderr)
            return 2
        report = validate(bom, cfg, only=_csv_set(args.only) or None)
        reports.append(report)
        if args.fail_on != "never" and report.failed(Severity[args.fail_on.upper()]):
            failed = True

    if args.format == "html":
        text = render(reports, min_sev)
    elif args.format in ("text", "markdown"):
        text = "\n\n".join(render(r, min_sev) for r in reports)
    else:
        text = "\n\n".join(render(r) for r in reports)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    else:
        print(text)
    return 1 if failed else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
