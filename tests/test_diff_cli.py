import json

from ebom_validator.cli import main

HEADER = "Item ID,Revision,Parent,Find No,Quantity,UoM,Release Status\n"
ROOT = "BOOK-100,A,,,1,EA,Released\n"
SHELF = "SHELF,B,BOOK-100,10,4,EA,Released\n"
SHELF_NEW = "SHELF,C,BOOK-100,10,6,BOX,In Work\n"
BRACE = "BRACE,A,BOOK-100,20,2,EA,Released\n"
CAP = "CAP,A,BOOK-100,30,1,EA,Released\n"


def test_diff_json_groups_related_changes(tmp_path, capsys):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text(HEADER + ROOT + SHELF + BRACE)
    new.write_text(HEADER + ROOT + SHELF_NEW + CAP)
    assert main(["diff", str(old), str(new), "-f", "json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [x["item_id"] for x in result["added"]] == ["CAP"]
    assert [x["item_id"] for x in result["removed"]] == ["BRACE"]
    assert len(result["changed"]) == 1
    assert result["changed"][0] == {
        "parent_id": "BOOK-100", "item_id": "SHELF", "find_number": "10",
        "fields": {"quantity": {"old": "4", "new": "6"}, "revision": {"old": "B", "new": "C"},
                   "uom": {"old": "EA", "new": "BOX"},
                   "release_status": {"old": "Released", "new": "In Work"}},
    }


def test_diff_text_and_row_order(tmp_path, capsys):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text(HEADER + ROOT + SHELF + BRACE)
    new.write_text(HEADER + BRACE + SHELF + ROOT)
    assert main(["diff", str(old), str(new)]) == 0
    assert capsys.readouterr().out == "No BOM changes.\n"
    new.write_text(HEADER + CAP + SHELF_NEW + ROOT)
    assert main(["diff", str(old), str(new)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("+ CAP/A")
    assert lines[1].startswith("- BRACE/A")
    assert lines[2].startswith("~ SHELF")
    assert "quantity: 4 -> 6" in lines[2]


def test_diff_rejects_duplicate_identity_and_missing_input(tmp_path, capsys):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text(HEADER + ROOT + SHELF)
    assert main(["diff", str(old), str(new), "-f", "json"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "new.csv" in out.err
    new.write_text(HEADER + ROOT + SHELF + SHELF_NEW)
    assert main(["diff", str(old), str(new), "-f", "json"]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "duplicate BOM identity" in out.err and "SHELF" in out.err
