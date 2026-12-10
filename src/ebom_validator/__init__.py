"""ebom-validator: lint engineering BOM exports for integrity issues.

>>> from ebom_validator import load, validate
>>> report = validate(load("bom.csv"))
>>> report.errors
"""

__version__ = "0.2.0"

from .loaders import PRESETS, load, load_csv_text, load_json_data  # noqa: E402
from .model import BOM, BOMLine, Issue, Severity, ValidationReport  # noqa: E402
from .rules import Config, list_rules, rule  # noqa: E402
from .validator import validate  # noqa: E402

__all__ = [
    "__version__", "load", "load_csv_text", "load_json_data", "PRESETS",
    "BOM", "BOMLine", "Issue", "Severity", "ValidationReport",
    "Config", "list_rules", "rule", "validate",
]
