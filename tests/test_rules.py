import pytest

from ebom_validator import Config, load_csv_text, validate
from ebom_validator.rules import REGISTRY

HEADER = "Item ID,Revision,Name,Parent,Find No,Quantity,UoM,Release Status\n"


def run(body: str, **cfg):
    bom = load_csv_text(HEADER + body)
    return validate(bom, Config(**cfg) if cfg else None)


def ids(report):
    return sorted({i.rule_id for i in report.issues})


def test_clean_bom_has_no_issues():
    r = run(
        "A,1,Top,,,1,EA,Released\n"
        "B,1,Child,A,10,2,EA,Released\n"
        "C,1,Grandchild,B,10,1,EA,Released\n"
    )
    assert r.issues == []
    assert not r.failed()


def test_missing_item_id():
    r = run("A,1,Top,,,1,EA,Released\n,1,Nameless,A,10,1,EA,Released\n")
    assert "EBOM001" in ids(r)


def test_orphan_line():
    r = run("A,1,Top,,,1,EA,Released\nB,1,Child,ZZZ,10,1,EA,Released\n")
    orphan = [i for i in r.issues if i.rule_id == "EBOM002"]
    assert len(orphan) == 1 and orphan[0].item_id == "B" and orphan[0].row == 3


def test_level_jump_reports_the_line_that_skips_a_level():
    report = validate(load_csv_text("Level,Item ID\n0,A\n1,B\n3,C\n"))
    findings = [issue for issue in report.issues if issue.rule_id == "EBOM031"]
    assert [(i.row, i.item_id, i.severity.value) for i in findings] == [(4, "C", "ERROR")]


def test_level_jump_allows_contiguous_levels_and_ascents():
    report = validate(load_csv_text("Level,Item ID\n0,A\n1,B\n2,C\n1,D\n1,E\n"))
    assert "EBOM031" not in ids(report)


def test_multiple_roots():
    r = run("A,1,Top,,,1,EA,Released\nB,1,Other top,,,1,EA,Released\n")
    assert "EBOM003" in ids(r)


def test_circular_reference_reported_once():
    r = run(
        "A,1,Top,,,1,EA,Released\n"
        "B,1,X,A,10,1,EA,Released\n"
        "C,1,Y,B,10,1,EA,Released\n"
        "B,1,X,C,10,1,EA,Released\n"
    )
    cycles = [i for i in r.issues if i.rule_id == "EBOM004"]
    assert len(cycles) == 1
    assert "B -> C -> B" in cycles[0].message


def test_self_reference_is_a_cycle():
    r = run("A,1,Top,,,1,EA,Released\nB,1,X,B,10,1,EA,Released\n")
    assert "EBOM004" in ids(r)


def test_deep_bom_does_not_hit_recursion_limit():
    rows = ["P0,1,Top,,,1,EA,Released"]
    rows += [f"P{i},1,Part,P{i-1},10,1,EA,Released" for i in range(1, 5000)]
    r = run("\n".join(rows) + "\n")
    assert "EBOM004" not in ids(r)


def test_duplicate_line_and_find_number():
    r = run(
        "A,1,Top,,,1,EA,Released\n"
        "B,1,X,A,10,1,EA,Released\n"
        "B,1,X,A,10,1,EA,Released\n"
        "C,1,Y,A,10,1,EA,Released\n"
    )
    assert {"EBOM005", "EBOM006"} <= set(ids(r))


def test_revision_conflict():
    r = run("A,1,Top,,,1,EA,Released\nB,1,X,A,10,1,EA,Released\nB,2,X,A,20,1,EA,Released\n")
    assert "EBOM007" in ids(r)


@pytest.mark.parametrize("qty", ["0", "-1", "abc", ""])
def test_invalid_quantity(qty):
    r = run(f"A,1,Top,,,1,EA,Released\nB,1,X,A,10,{qty},EA,Released\n")
    assert "EBOM010" in ids(r)


def test_decimal_comma_quantity_is_valid():
    r = run('A,1,Top,,,1,EA,Released\nB,1,X,A,10,"2,5",KG,Released\n')
    assert "EBOM010" not in ids(r)


@pytest.mark.parametrize(("qty", "uom"), [
    ("2.5", "EA"), ("2.5", "each"), ("2.5", "Pc"), ("2,5", "pCs"), ("2.0000000000000001", "EA"),
])
def test_fractional_each_warns_for_countable_units(qty, uom):
    report = run(f'A,1,Top,,,1,EA,Released\nB,1,Part,A,10,"{qty}",{uom},Released\n')
    findings = [i for i in report.issues if i.rule_id == "EBOM030"]
    assert [(i.item_id, i.row, i.rule_name, i.severity.value) for i in findings] == [
        ("B", 3, "fractional-each", "WARNING"),
    ]


@pytest.mark.parametrize(("qty", "uom"), [
    ("2.5", "KG"), ("2.5", "M"), ("2.5", "L"), ("2.5", "BOX"),
    ("2", "EA"), ("2.0", "PCS"), ("2,0", "each"), ("2.5", ""),
    ("0", "PC"), ("-2.5", "EA"), ("abc", "EA"), ("", "EA"), ("NaN", "EA"), ("Infinity", "EA"),
])
def test_fractional_each_skips_other_or_invalid_values(qty, uom):
    report = run(f'A,1,Top,,,1,EA,Released\nB,1,Part,A,10,"{qty}",{uom},Released\n')
    assert "EBOM030" not in ids(report)


@pytest.mark.parametrize(("column", "value"), [("Quantity", "2.5"), ("UoM", "EA")])
def test_fractional_each_requires_both_columns(column, value):
    bom = load_csv_text(f"Item ID,{column}\nB,{value}\n")
    assert "EBOM030" not in validate(bom).rules_run


def test_root_needs_no_quantity_or_uom():
    r = run("A,1,Top,,,,,Released\nB,1,X,A,10,1,EA,Released\n")
    assert r.issues == []


def test_missing_and_disallowed_uom():
    r = run("A,1,Top,,,1,EA,Released\nB,1,X,A,10,1,,Released\nC,1,Y,A,20,1,BOX,Released\n",
            allowed_uoms=frozenset({"EA"}))
    msgs = [i.message for i in r.issues if i.rule_id == "EBOM011"]
    assert len(msgs) == 2


def test_obsolete_and_unreleased_under_released():
    r = run(
        "A,1,Top,,,1,EA,Released\n"
        "B,1,X,A,10,1,EA,Obsolete\n"
        "C,1,Y,A,20,1,EA,In Work\n"
    )
    found = ids(r)
    assert "EBOM020" in found and "EBOM021" in found
    # obsolete child is reported once as obsolete, not also as unreleased-under-released
    assert not any(i.rule_id == "EBOM021" and i.item_id == "B" for i in r.issues)


def test_teamcenter_status_list_counts_as_released():
    r = run('A,1,Top,,,1,EA,"TCM Released, Approved"\nB,1,X,A,10,1,EA,TCM Released\n')
    assert r.issues == []


def test_custom_released_states():
    r = run("A,1,Top,,,1,EA,Prod\nB,1,X,A,10,1,EA,Prod\n", released_states=frozenset({"prod"}))
    assert r.issues == []


def test_rules_skip_when_column_missing():
    bom = load_csv_text("Part Number,Parent\nA,\nB,A\n")
    r = validate(bom)
    assert r.issues == []
    assert "EBOM020" not in r.rules_run and "EBOM002" in r.rules_run


def test_disable_rule_by_id_and_name():
    body = "A,1,Top,,,1,EA,Released\nB,1,X,A,10,1,EA,In Work\n"
    r = run(body, disabled_rules={"EBOM021", "unreleased-component"})
    assert r.issues == []


def test_only_filter():
    bom = load_csv_text(HEADER + "A,1,Top,,,1,EA,Released\nB,1,X,ZZZ,10,0,EA,Obsolete\n")
    r = validate(bom, only=["EBOM002"])
    assert ids(r) == ["EBOM002"]


def test_issues_sorted_errors_first():
    r = run("A,1,Top,,,1,EA,Released\nB,1,,A,10,1,EA,Released\nC,1,Y,ZZZ,10,1,EA,Released\n")
    ranks = [i.severity.rank for i in r.issues]
    assert ranks == sorted(ranks, reverse=True)


def test_every_rule_has_unique_id_and_name():
    names = [r.name for r in REGISTRY.values()]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("part_number", ["ABC 123", "ABC\u00a0123", "ABC\t123"])
def test_whitespace_in_part_number_flagged(part_number):
    r = run(f"{part_number},1,Top,,,1,EA,Released\n")
    assert "EBOM032" in ids(r)


def test_clean_part_number_not_flagged():
    r = run("ABC-123,1,Top,,,1,EA,Released\n")
    assert "EBOM032" not in ids(r)
