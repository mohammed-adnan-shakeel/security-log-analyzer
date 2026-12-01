from app.detection.base import DetectionRule
from app.detection.rules.brute_force import BruteForceRule
from app.detection.rules.password_spray import PasswordSprayRule
from app.detection.rules.privilege_change import PrivilegeChangeRule
from app.detection.rules.suspicious_login import SuspiciousLoginRule

ALL_RULES: list[type[DetectionRule]] = [
    BruteForceRule,
    PasswordSprayRule,
    SuspiciousLoginRule,
    PrivilegeChangeRule,
]

RULE_REGISTRY: dict[str, type[DetectionRule]] = {
    cls.rule_code: cls for cls in ALL_RULES
}