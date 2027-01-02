# ebom-validator

[![CI](https://github.com/VenuGarlapati26/ebom-validator/actions/workflows/ci.yml/badge.svg)](https://github.com/VenuGarlapati26/ebom-validator/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/ebom-validator.svg)](https://pypi.org/project/ebom-validator/)
[![Python](https://img.shields.io/pypi/pyversions/ebom-validator.svg)](https://pypi.org/project/ebom-validator/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**A linter for engineering bills of materials.** Point it at a BOM export from
Teamcenter, Windchill, SAP or a spreadsheet and it reports the structural and
data problems that break releases: orphaned lines, circular references,
duplicate find numbers, unreleased children under released assemblies,
obsolete parts, bad quantities and missing units.

Zero runtime dependencies. Works as a CLI, a Python library, a GitHub Action
and a pre-commit hook.

```text
$ ebom-validator check examples/teamcenter_export.csv
✖ ERROR   EBOM021 unreleased-under-released  row 4    TRK-111/A is 'In Work' but its parent TRK-110 is released.
✖ ERROR   EBOM010 invalid-quantity           row 5    TRK-112/C has quantity 0.
✖ ERROR   EBOM006 duplicate-find-number      row 6    Find no. 20 under TRK-110 is used by TRK-112, TRK-113.
✖ ERROR   EBOM020 obsolete-component         row 8    TRK-121/A has obsolete status 'Obsolete'.
✖ ERROR   EBOM002 orphan-line                row 10   TRK-130/A references parent 'TRK-999', which is not in the BOM.
✖ ERROR   EBOM004 circular-reference         row 11   Circular reference: TRK-140 -> TRK-141 -> TRK-140
⚠ WARNING EBOM011 missing-uom                row 6    TRK-113/A has no unit of measure.
⚠ WARNING EBOM007 revision-conflict          row 8    TRK-121 is used at revisions A, B.
...
examples/teamcenter_export.csv: 11 lines checked, 6 error(s), 3 warning(s), 3 info
```

## Why

BOM audits before a release are usually done by hand in a spreadsheet. PLM
systems enforce some rules, but exports get edited, merged and passed between
teams and suppliers, and the errors show up later as wrong builds, MRP
failures and ECO rework. `ebom-validator` makes those checks repeatable and
lets you run them automatically, the same way code is linted.

## Install

```bash
pip install ebom-validator           # CSV, TSV, JSON
pip install "ebom-validator[excel]"  # + .xlsx
```

Requires Python 3.10+.

## Usage

### CLI

```bash
ebom-validator check bom.csv                       # auto-detects the export format
ebom-validator check bom.xlsx --preset windchill   # force a column preset
ebom-validator check bom.csv -f json -o report.json
ebom-validator check bom.csv -f sarif -o bom.sarif # GitHub code scanning
ebom-validator check bom.csv --fail-on warning     # stricter exit code for CI
ebom-validator check bom.csv --disable EBOM022,missing-name
ebom-validator check bom.csv --released-states "Released,Production" --allowed-uoms EA,KG,M
ebom-validator rules                               # list every rule
```

Exit codes: `0` clean, `1` issues at or above `--fail-on`, `2` the file could not be read.

### Compare two BOMs

```sh
ebom-validator diff old.csv new.csv
ebom-validator diff old.csv new.csv -f json
```

The comparison matches rows by parent, item and find number regardless of their
input order. It reports additions, removals, and changes to quantity, revision,
unit or release status. Values are compared as loaded, without unit conversion.
The command exits with 0 after a successful comparison (even if differences
exist) and 2 if an input cannot be read or has an ambiguous duplicate row key.

### Python

```python
from ebom_validator import Config, load, validate

bom = load("bom.csv")                      # or load_csv_text(...), load_json_data(...)
report = validate(bom, Config(allowed_uoms=frozenset({"EA", "KG"})))

print(report.errors, report.warnings)
for issue in report.issues:
    print(issue.severity.value, issue.rule_id, issue.item_id, issue.message)
```

### GitHub Action

```yaml
- uses: VenuGarlapati26/ebom-validator@v0.2.0
  with:
    files: boms/*.csv
    fail-on: error
```

A Markdown summary of the issues is added to the job summary.

### pre-commit

```yaml
repos:
  - repo: https://github.com/VenuGarlapati26/ebom-validator
    rev: v0.2.0
    hooks:
      - id: ebom-validator
```

## Supported inputs

| Format | Notes |
|---|---|
| CSV / TSV | Delimiter is auto-detected (`,` `;` `\t` `\|`). |
| JSON | A list of lines, `{"lines": [...]}`, or a nested tree with `children`. |
| Excel `.xlsx` | Needs the `excel` extra. `--sheet` picks a sheet. |

Columns are matched by name, case- and punctuation-insensitively. Presets map
common export headers:

| Preset | Example headers |
|---|---|
| `teamcenter` | `Item ID`, `Revision`, `Object Name`, `Find No.`, `bl_quantity`, `Release Status`, `bl_level_starting_0` |
| `windchill` | `Number`, `Version`, `Name`, `Line Number`, `Quantity`, `Unit`, `State`, `Level` |
| `sap` | `Component number`, `Explosion level` (`..2` style works), `Item`, `Component quantity`, `Component unit` |
| `generic` | `item_id`/`part_number`, `parent`, `find_number`, `qty`, `uom`, `status` |

Only a part number column is required. **Indented exports** that have a level
column but no parent column are supported: parents are derived from the levels.
Rules that need a column the export does not have are skipped, so you never get
release-state noise from a file without a status column.

## Rules

| ID | Name | Severity | Checks |
|---|---|---|---|
| EBOM001 | missing-item-id | error | Line has no part number |
| EBOM002 | orphan-line | error | Parent reference not found in the BOM |
| EBOM003 | multiple-roots | warning | More than one top-level item |
| EBOM004 | circular-reference | error | Assembly contains itself, directly or indirectly |
| EBOM005 | duplicate-line | warning | Same child repeated under the same parent |
| EBOM006 | duplicate-find-number | error | Two different children share a find number |
| EBOM007 | revision-conflict | warning | Same item used at different revisions |
| EBOM010 | invalid-quantity | error | Quantity missing, non-numeric, zero or negative |
| EBOM011 | missing-uom | warning | Unit of measure missing or not in the allowed list |
| EBOM012 | missing-name | info | No name/description |
| EBOM013 | missing-design | error | No CAD/design data attached |
| EBOM020 | obsolete-component | error | Obsolete/cancelled part in use |
| EBOM021 | unreleased-under-released | error | Released parent with an unreleased child |
| EBOM022 | unreleased-component | info | Part not in a released state |
| EBOM031 | level-jump | error | An indented line is more than one level deeper than the preceding line |
| EBOM032 | whitespace-in-part-number | warning | Part number contains whitespace or non-printable characters |

Released and obsolete status names are configurable. Teamcenter-style status
lists such as `TCM Released, Approved` are understood.

## Large exports

To time loading and validating a synthetic assembly with all 16 rules enabled:

```bash
python benchmarks/generate_bom.py 200000 > bom.csv
python -m timeit -n 1 -r 1 -s "import gc; gc.enable(); from ebom_validator import load, validate" "validate(load('bom.csv'))"
```

The CSV has one top assembly and up to 100 components per subassembly,
including a shared bolt. The table compares the median of eight runs on
`f27e13b` with the same workload after the changes (Linux, Ryzen 9 270,
CPython 3.12.13). Each sample used a fresh process and a warm file cache.
Timings exclude CSV generation and imports.

| BOM lines | Wall (s) | CPU (s) | Peak RSS (MiB) |
|---:|---:|---:|---:|
| 10,000 | 0.071 → 0.065 | 0.071 → 0.065 | 28.3 → 25.5 |
| 100,000 | 0.925 → 0.750 | 0.925 → 0.750 | 134.8 → 110.2 |
| 200,000 | 2.090 → 1.622 | 2.090 → 1.622 | 255.1 → 193.8 |

## Dashboard (optional)

The repo also contains a FastAPI service and React dashboard that run the same
rules against a live Teamcenter server (demo data is used if none is
configured):

```bash
cp .env.example .env   # set TC_BASE_URL / TC_USERNAME / TC_PASSWORD
docker-compose up      # API on :8001, dashboard on :3000
```

Set `VITE_API_URL` to point the dashboard at an API running somewhere else.

## Contributing

New rules, export presets and sample files from other PLM systems are very
welcome. Adding a rule is one decorated function plus a test. See
[CONTRIBUTING.md](CONTRIBUTING.md) and the issues labelled
[`good first issue`](https://github.com/VenuGarlapati26/ebom-validator/labels/good%20first%20issue).

Please anonymise any real BOM data before sharing it.

## Contributors

Thanks to everyone who has improved ebom-validator:

| Contributor | Contribution |
|---|---|
| [@Tejaa11](https://github.com/Tejaa11) | `EBOM031` level-jump rule for indented exports ([#34](https://github.com/VenuGarlapati26/ebom-validator/pull/34)) |
| [@rishav-raj-genx](https://github.com/rishav-raj-genx) | Multi-stage frontend Dockerfile with configurable API URL ([#33](https://github.com/VenuGarlapati26/ebom-validator/pull/33)) |
| [@Phantom6Paradise7](https://github.com/Phantom6Paradise7) | `EBOM032` whitespace-in-part-number rule ([#32](https://github.com/VenuGarlapati26/ebom-validator/pull/32)) |
| [@suirindo](https://github.com/suirindo) | `ebom-validator diff` command to compare two BOM revisions ([#46](https://github.com/VenuGarlapati26/ebom-validator/pull/46)) |

Your name could be next. Pick any [`good first issue`](https://github.com/VenuGarlapati26/ebom-validator/labels/good%20first%20issue).

## License

MIT © Venu Garlapati
