# Changelog

## 0.1.0 — unreleased

First release as an installable package.

* `ebom_validator` Python library and `ebom-validator` CLI, with no runtime dependencies.
* Loaders for CSV/TSV, JSON (flat or tree) and Excel (`[excel]` extra).
* Column presets for Teamcenter, Windchill, SAP and generic exports, with auto-detection.
* Parents derived from level numbers in indented exports, including SAP `..2` style levels.
* 16 rules covering structure, line data and release state, including skipped levels in indented exports (EBOM031) and whitespace in part numbers (EBOM032).
* Text, JSON, Markdown and SARIF output; CI-friendly exit codes.
* GitHub Action and pre-commit hook.
* Requires Python 3.10+ (3.9 reached end-of-life in October 2025).
* FastAPI backend now uses the package rule engine, and Teamcenter credentials come from environment variables.
