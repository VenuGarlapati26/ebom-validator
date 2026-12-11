"""Compare two BOMs by parent, item and find number."""

from __future__ import annotations

from typing import Any

from .model import BOM, BOMLine

_FIELDS = ("quantity", "revision", "uom", "release_status")
Key = tuple[str, str, str]


def _index(bom: BOM) -> dict[Key, BOMLine]:
    index: dict[Key, BOMLine] = {}
    for line in bom:
        key = (line.parent_id or "", line.item_id, line.find_number or "")
        if key in index:
            raise ValueError(f"{bom.source or 'BOM'}: duplicate BOM identity {key!r} (row {line.row})")
        index[key] = line
    return index


def _identity(line: BOMLine) -> dict[str, Any]:
    return {"parent_id": line.parent_id, "item_id": line.item_id, "find_number": line.find_number}


def _record(line: BOMLine) -> dict[str, Any]:
    return {**_identity(line), **{field: getattr(line, field) for field in _FIELDS}}


def compare_boms(old: BOM, new: BOM) -> dict[str, list[dict[str, Any]]]:
    before, after = _index(old), _index(new)
    changed = []
    for key in sorted(before.keys() & after.keys()):
        fields = {}
        for field in _FIELDS:
            a, b = getattr(before[key], field), getattr(after[key], field)
            if a != b:
                fields[field] = {"old": a, "new": b}
        if fields:
            changed.append({**_identity(after[key]), "fields": fields})
    return {
        "added": [_record(after[key]) for key in sorted(after.keys() - before.keys())],
        "removed": [_record(before[key]) for key in sorted(before.keys() - after.keys())],
        "changed": changed,
    }


def _show(value: str | None) -> str:
    return value if value is not None else "(unset)"


def render_diff_text(result: dict[str, list[dict[str, Any]]]) -> str:
    lines = []
    for category, sign in (("added", "+"), ("removed", "-"), ("changed", "~")):
        for entry in result[category]:
            item = entry["item_id"]
            suffix = f" (parent: {_show(entry['parent_id'])}, find: {_show(entry['find_number'])})"
            if category == "changed":
                edits = [
                    f"{field}: {_show(v['old'])} -> {_show(v['new'])}" for field, v in entry["fields"].items()
                ]
                lines.append(f"{sign} {item}{suffix}: " + "; ".join(edits))
            else:
                label = f"{item}/{entry['revision']}" if entry["revision"] else item
                lines.append(f"{sign} {label}{suffix}, qty: {_show(entry['quantity'])}")
    return "\n".join(lines) or "No BOM changes."
