"""Load BOM exports (CSV, TSV, JSON, Excel) into a :class:`BOM`.

Column names differ between PLM systems, so loading goes through a
*column map*: canonical field -> list of accepted header names. Built-in
presets cover common Teamcenter, Windchill and SAP export headers, and
``auto`` picks whichever preset matches the most headers.

Indented ("level") exports without an explicit parent column are supported:
parents are derived from the level numbers in file order.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Union

from .model import BOM, BOMLine

CANONICAL_FIELDS = (
    "item_id",
    "revision",
    "name",
    "parent_id",
    "find_number",
    "quantity",
    "uom",
    "release_status",
    "has_design",
    "level",
)

# Header aliases are compared case-insensitively with spaces, dots,
# underscores and hyphens removed, so "Find No." == "find_no" == "FindNo".
GENERIC: Dict[str, List[str]] = {
    "item_id": ["item_id", "item", "part_number", "part", "number", "pn", "component"],
    "revision": ["revision", "rev", "version"],
    "name": ["name", "description", "object_name", "part_name"],
    "parent_id": ["parent_id", "parent", "parent_item", "parent_number", "parent_part"],
    "find_number": ["find_number", "find_no", "find_num", "line_number", "item_number", "position"],
    "quantity": ["quantity", "qty"],
    "uom": ["uom", "unit", "unit_of_measure", "units"],
    "release_status": ["release_status", "status", "state", "lifecycle_state", "lifecycle"],
    "has_design": ["has_design", "has_cad", "cad_attached", "design"],
    "level": ["level", "bom_level", "lvl", "indent"],
}

PRESETS: Dict[str, Dict[str, List[str]]] = {
    "generic": GENERIC,
    "teamcenter": {
        "item_id": ["bl_item_item_id", "item_id", "item id"],
        "revision": ["bl_rev_item_revision_id", "revision", "item_revision_id", "revision id"],
        "name": ["bl_rev_object_name", "object_name", "object name", "name"],
        "parent_id": ["parent_item_id", "parent item id", "parent"],
        "find_number": ["bl_sequence_no", "find no", "find_no", "sequence no"],
        "quantity": ["bl_quantity", "quantity", "qty"],
        "uom": ["bl_uom", "uom", "unit of measure"],
        "release_status": ["bl_rev_release_status_list", "release_status_list", "release status", "release_status"],
        "has_design": ["has_design", "has cad"],
        "level": ["bl_level_starting_0", "level"],
    },
    "windchill": {
        "item_id": ["number", "part number"],
        "revision": ["version", "revision"],
        "name": ["name"],
        "parent_id": ["parent number", "parent"],
        "find_number": ["find number", "line number"],
        "quantity": ["quantity"],
        "uom": ["unit", "quantity unit"],
        "release_status": ["state", "life cycle state"],
        "has_design": ["has cad", "cad document"],
        "level": ["level"],
    },
    "sap": {
        "item_id": ["component", "component number", "material", "idnrk"],
        "revision": ["revision level", "revlv"],
        "name": ["object description", "component description", "maktx"],
        "parent_id": ["header material", "parent material", "matnr"],
        "find_number": ["item", "item number", "posnr"],
        "quantity": ["component quantity", "quantity", "menge"],
        "uom": ["component unit", "base unit", "meins"],
        "release_status": ["status", "material status"],
        "has_design": [],
        "level": ["explosion level", "level", "stufe"],
    },
}

_TRUE = {"1", "true", "yes", "y", "x"}
_FALSE = {"0", "false", "no", "n", ""}


def _norm(header: str) -> str:
    return "".join(ch for ch in header.strip().lower() if ch.isalnum())


def resolve_columns(headers: Sequence[str], column_map: Mapping[str, Sequence[str]]) -> Dict[str, str]:
    """Return canonical field -> actual header name for the given headers."""
    by_norm = {_norm(h): h for h in headers}
    resolved: Dict[str, str] = {}
    for field_name, aliases in column_map.items():
        for alias in list(aliases) + [field_name]:
            hit = by_norm.get(_norm(alias))
            if hit is not None and hit not in resolved.values():
                resolved[field_name] = hit
                break
    return resolved


def detect_preset(headers: Sequence[str]) -> str:
    """Pick the preset whose aliases match the most headers.

    System-specific presets win ties, because their aliases are narrower;
    ``generic`` is used only when it matches strictly more columns.
    """
    best, best_score = "generic", -1
    for name in ("teamcenter", "windchill", "sap", "generic"):
        score = len(resolve_columns(headers, PRESETS[name]))
        if score > best_score:
            best, best_score = name, score
    return best


def _parse_bool(value: object) -> Optional[bool]:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in _TRUE:
        return True
    if s in _FALSE:
        return False
    return None


def _parse_level(value: object) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    s = str(value).strip().lstrip(".")  # SAP indents like "..2"
    try:
        return int(float(s))
    except ValueError:
        return None


def _clean(value: object) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def rows_to_bom(
    rows: Iterable[Mapping[str, object]],
    headers: Sequence[str],
    preset: str = "auto",
    column_map: Optional[Mapping[str, Sequence[str]]] = None,
    source: Optional[str] = None,
) -> BOM:
    """Convert dict rows into a BOM using a preset or custom column map."""
    if column_map is None:
        if preset == "auto":
            preset = detect_preset(headers)
        if preset not in PRESETS:
            raise ValueError(f"Unknown preset {preset!r}. Choose from: auto, {', '.join(PRESETS)}")
        column_map = PRESETS[preset]

    cols = resolve_columns(headers, column_map)
    if "item_id" not in cols:
        raise ValueError(
            "Could not find an item/part number column. "
            f"Headers seen: {list(headers)}. Use --preset or a custom column map."
        )

    mapped_headers = set(cols.values())
    lines: List[BOMLine] = []
    for i, row in enumerate(rows, start=2):  # row 1 is the header
        def get(f, row=row):
            return row.get(cols[f]) if f in cols else None

        raw_item_id = get("item_id")
        item_id = _clean(raw_item_id)
        if item_id is None and not any(_clean(v) for v in row.values()):
            continue  # skip fully blank rows
        extra = {k: v for k, v in row.items() if k not in mapped_headers}
        if isinstance(raw_item_id, str):
            extra["_raw_item_id"] = raw_item_id
        lines.append(
            BOMLine(
                item_id=item_id or "",
                revision=_clean(get("revision")),
                name=_clean(get("name")),
                parent_id=_clean(get("parent_id")),
                find_number=_clean(get("find_number")),
                quantity=_clean(get("quantity")),
                uom=_clean(get("uom")),
                release_status=_clean(get("release_status")),
                has_design=_parse_bool(get("has_design")),
                level=_parse_level(get("level")),
                row=i,
                extra=extra,
            )
        )

    present = set(cols)
    if "parent_id" not in cols and "level" in cols:
        _derive_parents_from_levels(lines)
        present.add("parent_id")
    return BOM(lines=lines, source=source, present_fields=frozenset(present))


def _derive_parents_from_levels(lines: List[BOMLine]) -> None:
    """Fill parent_id from an indented export: parent = last line one level up."""
    stack: list[tuple[int, str]] = []
    for line in lines:
        if line.level is None:
            continue
        while stack and stack[-1][0] >= line.level:
            stack.pop()
        line.parent_id = stack[-1][1] if stack and stack[-1][0] == line.level - 1 else None
        stack.append((line.level, line.item_id))


def load_csv_text(text: str, preset: str = "auto", delimiter: Optional[str] = None, source: Optional[str] = None,
                  column_map: Optional[Mapping[str, Sequence[str]]] = None) -> BOM:
    if delimiter is None:
        try:
            delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = reader.fieldnames or []
    return rows_to_bom(reader, headers, preset=preset, column_map=column_map, source=source)


def load_json_data(data: object, preset: str = "auto", source: Optional[str] = None,
                   column_map: Optional[Mapping[str, Sequence[str]]] = None) -> BOM:
    """Accept a list of objects, or {"lines": [...]}, or a nested tree with "children"."""
    if isinstance(data, dict) and "lines" in data:
        data = data["lines"]
    if isinstance(data, dict) and "children" in data:
        data = _flatten_tree(data)
    if not isinstance(data, list):
        raise ValueError("JSON BOM must be a list of lines, {'lines': [...]}, or a tree with 'children'.")
    headers: List[str] = []
    for row in data:
        for k in row:
            if k not in headers and k != "children":
                headers.append(k)
    return rows_to_bom(data, headers, preset=preset, column_map=column_map, source=source)


def _flatten_tree(node: dict, parent: Optional[str] = None, level: int = 0) -> List[dict]:
    row = {k: v for k, v in node.items() if k != "children"}
    row.setdefault("level", level)
    if parent is not None:
        row.setdefault("parent_id", parent)
    out = [row]
    item_key = next((k for k in ("item_id", "number", "part_number", "item") if k in node), None)
    me = node.get(item_key) if item_key else None
    for child in node.get("children", []) or []:
        out.extend(_flatten_tree(child, me, level + 1))
    return out


def load_excel(path: Union[str, Path], preset: str = "auto", sheet: Optional[str] = None,
               column_map: Optional[Mapping[str, Sequence[str]]] = None) -> BOM:
    try:
        from openpyxl import load_workbook  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise ImportError("Excel support needs openpyxl: pip install 'ebom-validator[excel]'") from exc
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[sheet] if sheet else wb.active
    rows_iter = ws.iter_rows(values_only=True)
    headers = [str(h) if h is not None else f"col{i}" for i, h in enumerate(next(rows_iter, []))]
    rows = [dict(zip(headers, r, strict=False)) for r in rows_iter]  # short rows are fine
    return rows_to_bom(rows, headers, preset=preset, column_map=column_map, source=str(path))


def load(path: Union[str, Path], preset: str = "auto", sheet: Optional[str] = None,
         column_map: Optional[Mapping[str, Sequence[str]]] = None) -> BOM:
    """Load a BOM file, choosing the reader from the file extension."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        return load_excel(p, preset=preset, sheet=sheet, column_map=column_map)
    text = p.read_text(encoding="utf-8-sig")
    if ext == ".json":
        return load_json_data(json.loads(text), preset=preset, source=str(p), column_map=column_map)
    delimiter = "\t" if ext == ".tsv" else None
    return load_csv_text(text, preset=preset, delimiter=delimiter, source=str(p), column_map=column_map)
