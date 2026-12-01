"""Default rule configs seeded per organization.

Rule *logic* lives in the rule classes. These values populate the
``detection_rules`` row so admins can tune per-org without code changes.
"""
from app.detection.rules import ALL_RULES

DEFAULT_RULE_SEEDS: list[dict] = [
    {
        "rule_code": cls.rule_code,
        "name": cls.name,
        "description": cls.description,
        "threshold": cls.default_threshold,
        "time_window_seconds": cls.default_time_window_seconds,
        "severity": cls.default_severity,
        "attack_technique": cls.default_attack_technique,
    }
    for cls in ALL_RULES
]