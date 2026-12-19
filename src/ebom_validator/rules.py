"""Validation rules.

Each rule is a function ``(bom, config) -> list[Issue]`` registered with
:func:`rule`. Adding a rule is a single decorated function, which keeps
contributions small: see CONTRIBUTING.md.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from itertools import pairwise
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Set

from .model import BOM, Issue, Severity


@dataclass
class Config:
    """Tunable behaviour. Status names are compared case-insensitively."""

    released_states: FrozenSet[str] = frozenset({"released", "production", "approved", "frozen", "rel"})
    obsolete_states: FrozenSet[str] = frozenset({"obsolete", "cancelled", "canceled", "inactive", "superseded"})
    disabled_rules: Set[str] = field(default_factory=set)
    allowed_uoms: Optional[FrozenSet[str]] = None  # None = accept any non-empty UoM

    def is_released(self, status: Optional[str]) -> bool:
        return status is not None and _status_tokens(status) & self.released_states != set()

    def is_obsolete(self, status: Optional[str]) -> bool:
        return status is not None and _status_tokens(status) & self.obsolete_states != set()


def _status_tokens(status: str) -> Set[str]:
    # Teamcenter can export a list like "TCM Released, Approved".
    parts = status.replace(";", ",").split(",")
    tokens = set()
    for p in parts:
        p = p.strip().lower()
        if p:
            tokens.add(p)
            tokens.update(p.split())
    return tokens


RuleFn = Callable[[BOM, Config], List[Issue]]


@dataclass
class Rule:
    id: str
    name: str
    severity: Severity
    summary: str
    fn: RuleFn
    requires: FrozenSet[str] = frozenset()


REGISTRY: Dict[str, Rule] = {}


def rule(id: str, name: str, severity: Severity, summary: str, requires: Iterable[str] = ()):
    """Register a validation rule."""

    def deco(fn: RuleFn) -> RuleFn:
        if id in REGISTRY:
            raise ValueError(f"Duplicate rule id {id}")
        REGISTRY[id] = Rule(id, name, severity, summary, fn, frozenset(requires))
        return fn

    return deco


def _issue(r_id: str, line, message: str, recommendation: str = "", severity: Optional[Severity] = None) -> Issue:
    r = REGISTRY[r_id]
    return Issue(
        rule_id=r.id,
        rule_name=r.name,
        severity=severity or r.severity,
        item_id=line.item_id if line is not None else "",
        message=message,
        recommendation=recommendation,
        row=getattr(line, "row", None),
    )


# ── Structural rules ─────────────────────────────────────────────────────


@rule("EBOM001", "missing-item-id", Severity.ERROR, "Line has no item/part number.")
def missing_item_id(bom: BOM, cfg: Config) -> List[Issue]:
    return [
        _issue("EBOM001", ln, f"Row {ln.row} has no item/part number.", "Fill in the part number or delete the row.")
        for ln in bom
        if not ln.item_id
    ]


@rule("EBOM002", "orphan-line", Severity.ERROR,
      "Line points to a parent that does not exist in the BOM.", requires=("parent_id",))
def orphan_line(bom: BOM, cfg: Config) -> List[Issue]:
    ids = {ln.item_id for ln in bom if ln.item_id}
    return [
        _issue("EBOM002", ln, f"{ln.label} references parent '{ln.parent_id}', which is not in the BOM.",
               "Add the parent assembly or correct the parent reference.")
        for ln in bom
        if ln.item_id and ln.parent_id and ln.parent_id not in ids
    ]


@rule("EBOM003", "multiple-roots", Severity.WARNING,
      "BOM has more than one top-level item.", requires=("parent_id",))
def multiple_roots(bom: BOM, cfg: Config) -> List[Issue]:
    roots = [ln for ln in bom if ln.item_id and not ln.parent_id]
    distinct = list(dict.fromkeys(ln.item_id for ln in roots))
    if len(distinct) <= 1:
        return []
    return [
        _issue("EBOM003", roots[0], f"Found {len(distinct)} top-level items: {', '.join(distinct[:10])}"
               + (" ..." if len(distinct) > 10 else ""),
               "A single EBOM should have one top assembly; check for lines missing a parent.")
    ]


@rule("EBOM004", "circular-reference", Severity.ERROR,
      "An assembly contains itself directly or indirectly.", requires=("parent_id",))
def circular_reference(bom: BOM, cfg: Config) -> List[Issue]:
    children: Dict[str, Set[str]] = defaultdict(set)
    for ln in bom:
        if ln.item_id and ln.parent_id:
            children[ln.parent_id].add(ln.item_id)

    first_line = {}
    for ln in bom:
        first_line.setdefault(ln.item_id, ln)

    issues: List[Issue] = []
    reported: Set[FrozenSet[str]] = set()
    WHITE, GREY, BLACK = 0, 1, 2
    color: Dict[str, int] = defaultdict(int)

    def visit(start: str) -> None:
        # iterative DFS so deep BOMs don't hit the recursion limit
        stack = [(start, iter(sorted(children.get(start, ()))))]
        path = [start]
        color[start] = GREY
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                color[node] = BLACK
                stack.pop()
                path.pop()
                continue
            if color[nxt] == GREY:
                cycle = path[path.index(nxt):] + [nxt]
                key = frozenset(cycle)
                if key not in reported:
                    reported.add(key)
                    issues.append(_issue("EBOM004", first_line.get(nxt),
                                         "Circular reference: " + " -> ".join(cycle),
                                         "Remove the line that makes an assembly use itself."))
            elif color[nxt] == WHITE:
                color[nxt] = GREY
                path.append(nxt)
                stack.append((nxt, iter(sorted(children.get(nxt, ())))))

    for node in sorted(set(children) | {c for cs in children.values() for c in cs}):
        if color[node] == WHITE:
            visit(node)
    return issues


@rule("EBOM005", "duplicate-line", Severity.WARNING,
      "Same child appears more than once under the same parent.", requires=("parent_id",))
def duplicate_line(bom: BOM, cfg: Config) -> List[Issue]:
    seen: Dict[tuple, int] = {}
    issues = []
    for ln in bom:
        if not ln.item_id or not ln.parent_id:
            continue
        key = (ln.parent_id, ln.item_id, ln.find_number)
        if key in seen:
            fn = f" (find no. {ln.find_number})" if ln.find_number else ""
            issues.append(_issue("EBOM005", ln,
                                 f"{ln.label} appears again under {ln.parent_id}{fn}; first seen on row {seen[key]}.",
                                 "Merge into one line with the combined quantity, "
                                 "or give each a distinct find number."))
        else:
            seen[key] = ln.row or 0
    return issues


@rule("EBOM006", "duplicate-find-number", Severity.ERROR,
      "Two different children share a find number under the same parent.", requires=("parent_id", "find_number"))
def duplicate_find_number(bom: BOM, cfg: Config) -> List[Issue]:
    by_slot: Dict[tuple, List] = defaultdict(list)
    for ln in bom:
        if ln.parent_id and ln.find_number:
            by_slot[(ln.parent_id, ln.find_number)].append(ln)
    issues = []
    for (parent, fn), lines in by_slot.items():
        items = list(dict.fromkeys(x.item_id for x in lines))
        if len(items) > 1:
            issues.append(_issue("EBOM006", lines[1],
                                 f"Find no. {fn} under {parent} is used by {', '.join(items)}.",
                                 "Each find number should identify one component position; renumber the duplicates."))
    return issues


@rule("EBOM007", "revision-conflict", Severity.WARNING,
      "The same item appears with different revisions.", requires=("revision",))
def revision_conflict(bom: BOM, cfg: Config) -> List[Issue]:
    revs: Dict[str, List] = defaultdict(list)
    for ln in bom:
        if ln.item_id and ln.revision:
            revs[ln.item_id].append(ln)
    issues = []
    for item, lines in revs.items():
        distinct = list(dict.fromkeys(x.revision for x in lines))
        if len(distinct) > 1:
            issues.append(_issue("EBOM007", lines[0],
                                 f"{item} is used at revisions {', '.join(distinct)}.",
                                 "Confirm mixed revisions are intended; usually every usage "
                                 "should move to the latest released revision."))
    return issues


# ── Line data rules ──────────────────────────────────────────────────────


@rule("EBOM010", "invalid-quantity", Severity.ERROR,
      "Quantity is missing, non-numeric, zero or negative.", requires=("quantity",))
def invalid_quantity(bom: BOM, cfg: Config) -> List[Issue]:
    issues = []
    for ln in bom:
        if not ln.item_id or (not ln.parent_id and bom.has_field("parent_id")):
            continue  # top assembly usually has no quantity
        q = ln.quantity
        if q is None:
            issues.append(_issue("EBOM010", ln, f"{ln.label} has no quantity.", "Enter the quantity used per parent."))
            continue
        try:
            value = float(q.replace(",", "."))
        except ValueError:
            issues.append(_issue("EBOM010", ln, f"{ln.label} has non-numeric quantity '{q}'.", "Use a number."))
            continue
        if value <= 0:
            issues.append(_issue("EBOM010", ln, f"{ln.label} has quantity {q}.", "Quantity must be greater than zero."))
    return issues


@rule("EBOM011", "missing-uom", Severity.WARNING,
      "Unit of measure is missing or not in the allowed list.", requires=("uom",))
def missing_uom(bom: BOM, cfg: Config) -> List[Issue]:
    issues = []
    allowed = {u.lower() for u in cfg.allowed_uoms} if cfg.allowed_uoms else None
    for ln in bom:
        if not ln.item_id or (not ln.parent_id and bom.has_field("parent_id")):
            continue  # top assembly usually has no UoM
        if not ln.uom:
            issues.append(_issue("EBOM011", ln, f"{ln.label} has no unit of measure.", "Set the UoM (e.g. EA, KG, M)."))
        elif allowed is not None and ln.uom.lower() not in allowed:
            issues.append(_issue("EBOM011", ln, f"{ln.label} uses unit '{ln.uom}', which is not allowed.",
                                 f"Use one of: {', '.join(sorted(allowed))}."))
    return issues


@rule("EBOM012", "missing-name", Severity.INFO, "Line has no name/description.", requires=("name",))
def missing_name(bom: BOM, cfg: Config) -> List[Issue]:
    return [_issue("EBOM012", ln, f"{ln.label} has no name or description.", "Add a description.")
            for ln in bom if ln.item_id and not ln.name]


@rule("EBOM013", "missing-design", Severity.ERROR,
      "Part has no associated CAD/design data.", requires=("has_design",))
def missing_design(bom: BOM, cfg: Config) -> List[Issue]:
    return [_issue("EBOM013", ln, f"{ln.label} has no associated CAD/design dataset.",
                   "Attach the design model before release.")
            for ln in bom if ln.item_id and ln.has_design is False]


# ── Release-state rules ──────────────────────────────────────────────────


@rule("EBOM020", "obsolete-component", Severity.ERROR,
      "An obsolete/cancelled part is used in the BOM.", requires=("release_status",))
def obsolete_component(bom: BOM, cfg: Config) -> List[Issue]:
    return [_issue("EBOM020", ln, f"{ln.label} has obsolete status '{ln.release_status}'.",
                   "Replace it with its successor part or remove the line.")
            for ln in bom if ln.item_id and cfg.is_obsolete(ln.release_status)]


@rule("EBOM021", "unreleased-under-released", Severity.ERROR,
      "A released assembly contains a child that is not released.", requires=("release_status", "parent_id"))
def unreleased_under_released(bom: BOM, cfg: Config) -> List[Issue]:
    status_of: Dict[str, Optional[str]] = {}
    for ln in bom:
        status_of.setdefault(ln.item_id, ln.release_status)
    issues = []
    for ln in bom:
        if not ln.parent_id or ln.parent_id not in status_of:
            continue
        if cfg.is_released(status_of[ln.parent_id]) and not cfg.is_released(ln.release_status) \
                and not cfg.is_obsolete(ln.release_status):
            issues.append(_issue("EBOM021", ln,
                                 f"{ln.label} is '{ln.release_status or 'no status'}' but its parent "
                                 f"{ln.parent_id} is released.",
                                 "Release the child first, or move the parent back to a working state."))
    return issues


@rule("EBOM022", "unreleased-component", Severity.INFO,
      "Part is not in a released state.", requires=("release_status",))
def unreleased_component(bom: BOM, cfg: Config) -> List[Issue]:
    return [_issue("EBOM022", ln, f"{ln.label} is '{ln.release_status or 'no status'}'.",
                   "Expected before a production release.")
            for ln in bom
            if ln.item_id and not cfg.is_released(ln.release_status) and not cfg.is_obsolete(ln.release_status)]


@rule("EBOM030", "fractional-each", Severity.WARNING,
      "A countable unit has a fractional quantity.", requires=("quantity", "uom"))
def fractional_each(bom: BOM, cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    for ln in bom:
        if not ln.item_id or not ln.quantity or not ln.uom or ln.uom.upper() not in {"EA", "EACH", "PC", "PCS"}:
            continue
        try:
            quantity = Decimal(ln.quantity.replace(",", "."))
        except InvalidOperation:
            continue
        if quantity.is_finite() and quantity > 0 and quantity != quantity.to_integral_value():
            issues.append(_issue("EBOM030", ln,
                                 f"{ln.label} has fractional quantity {ln.quantity} for unit '{ln.uom}'.",
                                 "Use a whole quantity or correct the unit of measure."))
    return issues


@rule("EBOM031", "level-jump", Severity.ERROR,
      "An indented line skips a level below the preceding line.", requires=("level",))
def level_jump(bom: BOM, cfg: Config) -> List[Issue]:
    issues = []
    for previous, line in pairwise(bom.lines):
        if previous.level is not None and line.level is not None and line.level > previous.level + 1:
            issues.append(_issue("EBOM031", line,
                                 f"{line.label} jumps from level {previous.level} to {line.level}.",
                                 "Restore the missing parent line or correct the level."))
    return issues


@rule("EBOM032", "whitespace-in-part-number", Severity.WARNING,
      "Part number contains whitespace or non-printable characters.")
def whitespace_in_part_number(bom: BOM, cfg: Config) -> List[Issue]:
    issues: List[Issue] = []
    for ln in bom:
        if not ln.item_id:
            continue
        raw = ln.extra.get("_raw_item_id")
        value = raw if isinstance(raw, str) else ln.item_id
        if any(ch.isspace() or not ch.isprintable() for ch in value):
            issues.append(_issue("EBOM032", ln,
                                 f"{ln.label} contains whitespace or non-printable characters.",
                                 "Remove spaces, tabs, or non-printable characters from the part number."))
    return issues


def list_rules() -> List[Rule]:
    return [REGISTRY[k] for k in sorted(REGISTRY)]
