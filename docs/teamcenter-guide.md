# Validating a Teamcenter Structure Manager export, step by step

This guide is for BOM engineers who are not developers. You export a BOM from
Teamcenter, run one command, and get a list of problems with the row each one is
on and a suggested fix.

The output shown below comes from the sample export in this repository,
[`examples/teamcenter_export.csv`](../examples/teamcenter_export.csv). Your own
export will show different items.

## 1. Export the BOM from Teamcenter

In Structure Manager (or the structure view in Active Workspace), open the
assembly you want to check and expand it to the levels you care about. Use the
export to Excel or CSV option.

Include these columns if you can:

| What it is | Teamcenter column names that are recognised |
|---|---|
| Part number | `Item ID`, `bl_item_item_id` |
| Revision | `Revision`, `bl_rev_item_revision_id` |
| Name | `Object Name`, `bl_rev_object_name` |
| Parent part | `Parent Item ID` |
| Find number | `Find No.`, `bl_sequence_no` |
| Quantity | `Quantity`, `bl_quantity` |
| Unit of measure | `Unit of Measure`, `bl_uom` |
| Release status | `Release Status`, `bl_rev_release_status_list` |
| Level (indented exports) | `Level`, `bl_level_starting_0` |

Only the part number column is required. A rule that needs a column your file
does not have is skipped, so an export without a status column does not produce
release-state noise.

If your export has a level column but no parent column (an indented export),
that is fine: the parents are worked out from the levels.

Column names are matched regardless of upper or lower case and punctuation.
Save the file as `.csv` or `.xlsx`.

## 2. Install ebom-validator

You need Python 3.9 or newer.

```bash
pip install "ebom-validator[excel]"
```

The `[excel]` part adds support for `.xlsx` files. If you only use CSV, plain
`pip install ebom-validator` is enough.

## 3. Run the check

From the folder that contains your export:

```bash
ebom-validator check export.xlsx --preset teamcenter
```

`--preset teamcenter` tells the tool to expect Teamcenter column names. Without
it, the tool tries to detect the export format on its own.

Try it on the sample first:

```bash
ebom-validator check examples/teamcenter_export.csv --preset teamcenter
```

Output (shortened; each issue is followed by its fix hint, marked `→`):

```text
✖ ERROR   EBOM021 unreleased-under-released  row 4    TRK-111/A is 'In Work' but its parent TRK-110 is released.
✖ ERROR   EBOM010 invalid-quantity           row 5    TRK-112/C has quantity 0.
✖ ERROR   EBOM006 duplicate-find-number      row 6    Find no. 20 under TRK-110 is used by TRK-112, TRK-113.
✖ ERROR   EBOM020 obsolete-component         row 8    TRK-121/A has obsolete status 'Obsolete'.
✖ ERROR   EBOM002 orphan-line                row 10   TRK-130/A references parent 'TRK-999', which is not in the BOM.
✖ ERROR   EBOM004 circular-reference         row 11   Circular reference: TRK-140 -> TRK-141 -> TRK-140
⚠ WARNING EBOM011 missing-uom                row 6    TRK-113/A has no unit of measure.
⚠ WARNING EBOM007 revision-conflict          row 8    TRK-121 is used at revisions A, B.
⚠ WARNING EBOM005 duplicate-line             row 9    TRK-121/B appears again under TRK-120 (find no. 10); first seen on row 8.
...
examples/teamcenter_export.csv: 11 lines checked, 6 error(s), 3 warning(s), 3 info
```

The `row` number counts lines in the file, with the header as row 1, so it
matches the row number Excel shows.

The exit code is `0` when the file is clean, `1` when there are errors (or
issues at or above the level set with `--fail-on`), and `2` when the file could
not be read.

## 4. Read the output and fix the common problems

Every line is one issue: its severity, the rule, the row, the item, what is
wrong, and a fix hint on the next line.

- **ERROR** blocks a release. Fix these first.
- **WARNING** should be looked at before a release.
- **INFO** is for awareness only. For example, `EBOM022` lists parts that are
  not released yet, which is expected before a production release.

Common issues in Teamcenter exports:

| Rule | What it means | What to do |
|---|---|---|
| `EBOM021 unreleased-under-released` | A released assembly has a child that is still `In Work`. | Release the child first, or move the parent back to a working state. |
| `EBOM020 obsolete-component` | An obsolete part is still used. | Replace it with its successor part or remove the line. |
| `EBOM010 invalid-quantity` | The quantity is missing, not a number, zero or negative. | Enter a quantity greater than zero. |
| `EBOM011 missing-uom` | The unit of measure is empty. | Set the UoM, for example `EA`, `KG` or `M`. |
| `EBOM006 duplicate-find-number` | Two different children under one parent share a find number. | Renumber one of them. |
| `EBOM005 duplicate-line` | The same child appears twice under the same parent. | Merge the lines and combine the quantities, or give each a distinct find number. |
| `EBOM002 orphan-line` | The parent named on the line is not in the export. | Add the parent assembly, or correct the parent reference. |
| `EBOM004 circular-reference` | An assembly contains itself. | Remove the line that causes the loop. |
| `EBOM007 revision-conflict` | The same item is used at different revisions. | Check that the mixed revisions are intended. |

If your site uses other names for released or obsolete states, pass them with
`--released-states` (see the [README](../README.md#cli)). Teamcenter-style
status lists such as `TCM Released, Approved` are understood as they are.

## Share the result

To send the findings to someone who does not use a terminal, write a Markdown
table or a JSON file:

```bash
ebom-validator check export.xlsx --preset teamcenter -f markdown -o report.md
ebom-validator check export.xlsx --preset teamcenter -f json -o report.json
```

`ebom-validator rules` lists every rule with its severity.

## Before you share an export

Do not share real company BOM data in public issues or pull requests. Replace
part numbers and names with made-up ones first.
