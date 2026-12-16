"""Render a ValidationReport as text, JSON, Markdown, HTML or SARIF."""

from __future__ import annotations

import json
from html import escape

from . import __version__
from .model import Severity, ValidationReport
from .rules import REGISTRY

_ICON = {Severity.ERROR: "✖", Severity.WARNING: "⚠", Severity.INFO: "ℹ"}


def to_text(report: ValidationReport, min_severity: Severity = Severity.INFO) -> str:
    out = []
    shown = [i for i in report.issues if i.severity.rank >= min_severity.rank]
    for i in shown:
        where = f"row {i.row}" if i.row else "-"
        out.append(f"{_ICON[i.severity]} {i.severity.value:<7} {i.rule_id} {i.rule_name:<26} {where:<8} {i.message}")
        if i.recommendation:
            out.append(f"{'':>45}→ {i.recommendation}")
    out.append("")
    out.append(
        f"{report.source or 'BOM'}: {report.total_lines} lines checked, "
        f"{report.errors} error(s), {report.warnings} warning(s), {report.infos} info"
    )
    return "\n".join(out)


def to_json(report: ValidationReport) -> str:
    return json.dumps(report.to_dict(), indent=2)


def to_markdown(report: ValidationReport, min_severity: Severity = Severity.INFO) -> str:
    lines = [
        f"## EBOM validation: {report.source or 'BOM'}",
        "",
        f"**{report.total_lines}** lines · **{report.errors}** errors · "
        f"**{report.warnings}** warnings · **{report.infos}** info",
        "",
    ]
    shown = [i for i in report.issues if i.severity.rank >= min_severity.rank]
    if not shown:
        lines.append("No issues found. ✅")
        return "\n".join(lines)
    lines += ["| Severity | Rule | Row | Item | Issue | Fix |", "|---|---|---|---|---|---|"]
    for i in shown:
        esc = lambda s: (s or "").replace("|", "\\|")  # noqa: E731
        lines.append(f"| {i.severity.value} | {i.rule_id} {i.rule_name} | {i.row or ''} | {esc(i.item_id)} "
                     f"| {esc(i.message)} | {esc(i.recommendation)} |")
    return "\n".join(lines)


_HTML_STYLE = """
body { margin: 2rem auto; padding: 0 1rem; max-width: 76rem; color: #182f44; font: 1rem/1.5 system-ui, sans-serif }
h1 { font-size: 1.6rem }
h2 { font-size: 1.15rem; margin: 2rem 0 .25rem; overflow-wrap: anywhere }
p { margin: .4rem 0 1rem }
.table { overflow-x: auto }
table { width: 100%; border-collapse: collapse; font-size: .9rem }
th, td { text-align: left; vertical-align: top; border-bottom: 1px solid #ccd8e2 }
th { background: #173e5f; color: white }
td { padding: .6rem; overflow-wrap: anywhere; min-width: 5rem }
td:nth-child(3) { min-width: 3rem }
td:nth-child(n+5) { min-width: 13rem }
td:first-child { font-weight: bold }
tbody tr:nth-child(even) { background: #f1f6fa }
button { width: 100%; padding: .7rem .6rem; border: 0; background: none; color: inherit;
         text-align: left; font: inherit; cursor: pointer; white-space: nowrap }
button:focus-visible { outline: 2px solid white; outline-offset: -4px }
button::after { content: " ↕" }
[aria-sort=ascending] button::after { content: " ↑" }
[aria-sort=descending] button::after { content: " ↓" }
"""

_HTML_SORT = """
const severity = { INFO: 0, WARNING: 1, ERROR: 2 };
const order = new Intl.Collator(undefined, { numeric: true, sensitivity: 'base' });
for (const table of document.querySelectorAll('table')) {
  const body = table.tBodies[0];
  const headers = table.tHead.rows[0].cells;
  for (const header of headers) {
    header.querySelector('button').addEventListener('click', () => {
      const ascending = header.getAttribute('aria-sort') !== 'ascending';
      for (const th of headers) th.removeAttribute('aria-sort');
      header.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');
      const key = row => {
        const value = row.cells[header.cellIndex].textContent;
        return header.cellIndex === 0 ? severity[value] : value;
      };
      const rows = Array.from(body.rows);
      rows.sort((a, b) => order.compare(key(a), key(b)) * (ascending ? 1 : -1));
      for (const row of rows) body.appendChild(row);
    });
  }
}
"""


def _html_section(report: ValidationReport, min_severity: Severity) -> str:
    source = escape(report.source or "BOM")
    parts = [
        f"<section><h2>{source}</h2>",
        f"<p>Lines checked: {report.total_lines} · Errors: {report.errors} · "
        f"Warnings: {report.warnings} · Info: {report.infos}</p>",
    ]
    rows = []
    for issue in report.issues:
        if issue.severity.rank < min_severity.rank:
            continue
        values = (issue.severity.value, f"{issue.rule_id} {issue.rule_name}", str(issue.row or ""),
                  issue.item_id, issue.message, issue.recommendation)
        rows.append("<tr>" + "".join(f"<td>{escape(value or '')}</td>" for value in values) + "</tr>")
    if rows:
        parts.append(f'<div class="table"><table aria-label="{source}"><thead><tr>')
        for label in ("Severity", "Rule", "Row", "Item", "Issue", "Fix"):
            parts.append(f'<th scope="col"><button type="button">{label}</button></th>')
        parts.append("</tr></thead><tbody>")
        parts.extend(rows)
        parts.append("</tbody></table></div>")
    elif report.issues:
        parts.append(f"<p>No issues at or above {min_severity.value}.</p>")
    else:
        parts.append("<p>No issues found.</p>")
    parts.append("</section>")
    return "\n".join(parts)


def to_html(report: ValidationReport | list[ValidationReport], min_severity: Severity = Severity.INFO) -> str:
    """Render one offline page, with an independently sortable table per BOM."""
    reports = [report] if isinstance(report, ValidationReport) else report
    sections = "\n".join(_html_section(r, min_severity) for r in reports)
    return (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>EBOM validation</title><style>{_HTML_STYLE}</style></head>\n"
        f"<body><h1>EBOM validation</h1>\n{sections}\n<script>{_HTML_SORT}</script></body></html>"
    )


def to_sarif(report: ValidationReport) -> str:
    """SARIF 2.1.0, so results show up in GitHub code scanning."""
    level = {Severity.ERROR: "error", Severity.WARNING: "warning", Severity.INFO: "note"}
    rules = [
        {"id": r.id, "name": r.name, "shortDescription": {"text": r.summary},
         "defaultConfiguration": {"level": level[r.severity]}}
        for r in (REGISTRY[k] for k in sorted(REGISTRY))
    ]
    results = []
    for i in report.issues:
        res = {"ruleId": i.rule_id, "level": level[i.severity], "message": {"text": i.message}}
        if report.source:
            loc = {"artifactLocation": {"uri": report.source}}
            if i.row:
                loc["region"] = {"startLine": i.row}
            res["locations"] = [{"physicalLocation": loc}]
        results.append(res)
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{"tool": {"driver": {"name": "ebom-validator", "version": __version__,
                                      "informationUri": "https://github.com/VenuGarlapati26/ebom-validator",
                                      "rules": rules}},
                  "results": results}],
    }
    return json.dumps(sarif, indent=2)


RENDERERS = {"text": to_text, "json": to_json, "markdown": to_markdown, "html": to_html, "sarif": to_sarif}
