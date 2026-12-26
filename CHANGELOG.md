# Changelog

## Unreleased

* Recognise German, French (accented and unaccented), and Spanish release and obsolete status names by default.

* Add `ebom-validator diff` to compare two BOMs in text or JSON. Thanks [@suirindo](https://github.com/suirindo) ([#46](https://github.com/VenuGarlapati26/ebom-validator/pull/46)).

## 0.2.0 — 2026-12-10

### New rules
* **EBOM031 `level-jump`** (error): an indented line is more than one level deeper than the line before it, which usually means a missing parent row. Thanks [@Tejaa11](https://github.com/Tejaa11) ([#34](https://github.com/VenuGarlapati26/ebom-validator/pull/34)).
* **EBOM032 `whitespace-in-part-number`** (warning): part numbers containing spaces, tabs, non-breaking spaces or non-printable characters, including leading and trailing ones that the loader used to trim silently. Thanks [@Phantom6Paradise7](https://github.com/Phantom6Paradise7) ([#32](https://github.com/VenuGarlapati26/ebom-validator/pull/32)).

### Dashboard
* Multi-stage frontend Dockerfile with a configurable API URL. Thanks [@rishav-raj-genx](https://github.com/rishav-raj-genx) ([#33](https://github.com/VenuGarlapati26/ebom-validator/pull/33)).
* Frontend upgraded to React 19 and Vite 8; backend dependencies updated (FastAPI 0.165, Pydantic 2.14).

### Fixes
* README: the GitHub Action example now pins a tag that exists (`@v0.2.0`).

## 0.1.0 — 2026-12-09

First release as an installable package.

* `ebom_validator` Python library and `ebom-validator` CLI, with no runtime dependencies.
* Loaders for CSV/TSV, JSON (flat or tree) and Excel (`[excel]` extra).
* Column presets for Teamcenter, Windchill, SAP and generic exports, with auto-detection.
* Parents derived from level numbers in indented exports, including SAP `..2` style levels.
* 14 rules covering structure, line data and release state.
* Text, JSON, Markdown and SARIF output; CI-friendly exit codes.
* GitHub Action and pre-commit hook.
* Requires Python 3.10+ (3.9 reached end-of-life in October 2025).
* FastAPI backend now uses the package rule engine, and Teamcenter credentials come from environment variables.
