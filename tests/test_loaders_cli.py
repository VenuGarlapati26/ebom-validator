import json
from pathlib import Path

import pytest

from ebom_validator import load, load_csv_text, load_json_data, validate
from ebom_validator.cli import main
from ebom_validator.loaders import detect_preset

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_detect_presets():
    assert detect_preset(["Number", "Version", "Name", "Parent Number", "Find Number", "Quantity", "Unit", "State"]) \
        == "windchill"
    assert detect_preset(["bl_item_item_id", "bl_rev_item_revision_id", "bl_quantity", "bl_level_starting_0"]) \
        == "teamcenter"
    assert detect_preset(["Explosion level", "Component number", "Object description", "Component quantity"]) == "sap"


def test_level_export_derives_parents():
    bom = load_csv_text("Level,Number,Quantity\n0,A,1\n1,B,1\n2,C,1\n1,D,1\n")
    parents = {ln.item_id: ln.parent_id for ln in bom}
    assert parents == {"A": None, "B": "A", "C": "B", "D": "A"}
    assert bom.has_field("parent_id")


def test_level_export_discards_old_branches_without_filling_gaps():
    bom = load_csv_text("Level,Number\n0,A\n1,B\n2,C\n1,D\n3,E\n4,F\n,Unknown\n2,G\n0,H\n2,I\n")
    assert [line.parent_id for line in bom] == [None, "A", "B", "A", None, "E", None, "D", None, None]


def test_sap_dotted_levels():
    bom = load_csv_text("Explosion level,Component number,Component quantity\n0,TOP,1\n.1,X,2\n..2,Y,3\n", preset="sap")
    assert [ln.parent_id for ln in bom] == [None, "TOP", "X"]


def test_semicolon_and_tab_delimiters():
    assert len(load_csv_text("Item;Parent\nA;\nB;A\n")) == 2
    assert len(load_csv_text("Item\tParent\nA\t\nB\tA\n")) == 2


def test_missing_item_column_raises():
    with pytest.raises(ValueError, match="item/part number"):
        load_csv_text("Foo,Bar\n1,2\n")


def test_unknown_preset_raises():
    with pytest.raises(ValueError, match="Unknown preset"):
        load_csv_text("Item\nA\n", preset="nope")


def test_blank_rows_skipped():
    bom = load_csv_text("Item,Parent\nA,\n,\nB,A\n")
    assert [ln.item_id for ln in bom] == ["A", "B"]


def test_json_tree_and_list():
    tree = {"item_id": "T", "children": [{"item_id": "C1", "children": [{"item_id": "G"}]}]}
    bom = load_json_data(tree)
    assert {ln.item_id: ln.parent_id for ln in bom} == {"T": None, "C1": "T", "G": "C1"}
    bom2 = load_json_data({"lines": [{"part_number": "A"}, {"part_number": "B", "parent": "A"}]})
    assert len(bom2) == 2


def test_excel_roundtrip(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Item ID", "Parent", "Quantity", "UoM"])
    ws.append(["A", None, 1, "EA"])
    ws.append(["B", "A", 0, "EA"])
    p = tmp_path / "bom.xlsx"
    wb.save(p)
    r = validate(load(p))
    assert [i.rule_id for i in r.issues] == ["EBOM010"]


@pytest.mark.parametrize("name", ["clean_bom.csv"])
def test_cli_clean_exit_zero(name, capsys):
    assert main(["check", str(EXAMPLES / name)]) == 0
    assert "0 error(s)" in capsys.readouterr().out


def test_cli_errors_exit_one(capsys):
    assert main(["check", str(EXAMPLES / "teamcenter_export.csv")]) == 1


def test_cli_fail_on_never(capsys):
    assert main(["check", "--fail-on", "never", str(EXAMPLES / "teamcenter_export.csv")]) == 0


def test_cli_json_and_sarif(tmp_path):
    out = tmp_path / "r.json"
    main(["check", "-f", "json", "-o", str(out), str(EXAMPLES / "teamcenter_export.csv")])
    data = json.loads(out.read_text())
    assert data["summary"]["errors"] > 0
    sarif = tmp_path / "r.sarif"
    main(["check", "-f", "sarif", "-o", str(sarif), str(EXAMPLES / "teamcenter_export.csv")])
    s = json.loads(sarif.read_text())
    assert s["version"] == "2.1.0" and s["runs"][0]["results"]


def test_cli_markdown(capsys):
    main(["check", "-f", "markdown", str(EXAMPLES / "windchill_indented.csv")])
    assert "| Severity |" in capsys.readouterr().out


def test_cli_missing_file(capsys):
    assert main(["check", "does-not-exist.csv"]) == 2


def test_cli_rules_lists_all(capsys):
    assert main(["rules"]) == 0
    assert "EBOM004" in capsys.readouterr().out


def test_all_examples_load():
    for f in EXAMPLES.iterdir():
        if f.suffix in (".csv", ".json"):
            assert len(load(f)) > 0
