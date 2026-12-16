from pathlib import Path

from ebom_validator import Issue, Severity, ValidationReport
from ebom_validator.cli import main
from ebom_validator.report import to_html

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


def test_html_escapes_source_and_cells_and_shows_summary():
    issue = Issue("R&1", "name<2", Severity.ERROR, 'A"B', "x < y & z", "Use 'A' > B", row=3)
    page = to_html(ValidationReport("parts & <tools>.csv", 12, [issue], []))
    assert "Lines checked: 12 · Errors: 1 · Warnings: 0 · Info: 0" in page
    assert "parts &amp; &lt;tools&gt;.csv" in page
    assert "R&amp;1 name&lt;2" in page
    assert "A&quot;B" in page
    assert "x &lt; y &amp; z" in page
    assert "Use &#x27;A&#x27; &gt; B" in page
    assert page.count('<button type="button">') == 6
    assert "<style>" in page and "<script>" in page
    assert ' src="' not in page and ' href="' not in page


def test_html_filtered_table_keeps_full_counts():
    issue = Issue("R", "rule", Severity.WARNING, "A", "Check quantity")
    page = to_html(ValidationReport(None, 1, [issue], []), Severity.ERROR)
    assert "Warnings: 1" in page
    assert "No issues at or above ERROR." in page
    assert "Check quantity" not in page and "<table" not in page


def test_cli_html_writes_one_page_for_multiple_files(tmp_path):
    path = tmp_path / "report.html"
    clean = str(EXAMPLES / "clean_bom.csv")
    bad = str(EXAMPLES / "teamcenter_export.csv")
    assert main(["check", clean, bad, "-f", "html", "--min-severity", "error", "-o", str(path)]) == 1
    page = path.read_text(encoding="utf-8")
    assert page.count("<!doctype html>") == page.count("</html>") == 1
    assert page.count("<section>") == 2
    assert "No issues found." in page and "clean_bom.csv" in page
    assert "teamcenter_export.csv" in page and "EBOM010" in page
    assert "<td>ERROR</td>" in page and "<td>WARNING</td>" not in page


def test_cli_html_clean_stdout(capsys):
    assert main(["check", str(EXAMPLES / "clean_bom.csv"), "-f", "html"]) == 0
    assert "No issues found." in capsys.readouterr().out
