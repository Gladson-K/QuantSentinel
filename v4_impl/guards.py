import fnmatch
import re
from dataclasses import dataclass


@dataclass
class Guard:
    id: str
    decision_ref: str
    path: str = "*"
    regex: str = ""
    key: str = ""
    assert_: str = "absent"
    severity: str = "warn"


def parse_guards(text):
    guards = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- "):
            if current:
                guards.append(current)
            current = Guard(id="", decision_ref="")
            line = line[2:]
        if current is None or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        fields = {
            "id": "id", "decision_ref": "decision_ref", "path": "path",
            "regex": "regex", "key": "key", "assert": "assert_", "severity": "severity",
        }
        if key in fields:
            setattr(current, fields[key], value)
    if current:
        guards.append(current)
    return [guard for guard in guards if guard.id]


def config_value(content, key):
    for line in content.splitlines():
        if "=" in line:
            name, value = line.split("=", 1)
            if name.strip() == key:
                return value.strip().strip('"').strip("'")
    return None


def evaluate(guard, changes):
    violations = []
    for change in changes:
        path = change.get("path", "")
        if not fnmatch.fnmatch(path, guard.path):
            continue
        content = change.get("content", "")
        matched = bool(guard.regex and re.search(guard.regex, content, re.IGNORECASE))
        if guard.assert_ == "absent" and matched:
            violations.append({"guard": guard.id, "path": path, "reason": f"forbidden pattern {guard.regex}"})
        elif guard.assert_ == "present" and not matched:
            violations.append({"guard": guard.id, "path": path, "reason": f"required pattern {guard.regex} missing"})
        elif guard.assert_ == "equals":
            actual = config_value(content, guard.key) if guard.key else None
            if actual is None or actual != guard.regex:
                violations.append(
                    {"guard": guard.id, "path": path, "reason": f"{guard.key} is {actual}, expected {guard.regex}"}
                )
    return violations


def evaluate_all(guards, changes):
    result = []
    for guard in guards:
        for violation in evaluate(guard, changes):
            result.append((guard, violation))
    return result
