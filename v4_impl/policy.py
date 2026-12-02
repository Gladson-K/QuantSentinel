from dataclasses import dataclass


@dataclass
class PolicyConfig:
    quiet_start: int = 22
    quiet_end: int = 7
    max_per_target: int = 5


class PolicyEngine:
    def __init__(self, config=None):
        self.config = config or PolicyConfig()
        self.counts = {}
        self.sent = {}
        self.suppressed = set()

    def key(self, alert):
        return (alert["target"], alert["decision_id"])

    def quiet(self, hour):
        if self.config.quiet_start > self.config.quiet_end:
            return hour >= self.config.quiet_start or hour < self.config.quiet_end
        return self.config.quiet_start <= hour < self.config.quiet_end

    def allow(self, alert, hour=None):
        key = self.key(alert)
        if key in self.suppressed:
            return False
        if hour is not None and self.quiet(hour) and alert["severity"] != "block":
            return False
        if self.counts.get(alert["target"], 0) >= self.config.max_per_target:
            return False
        return self.sent.get(key) != alert["text"]

    def record(self, alert, hour=None):
        if not self.allow(alert, hour):
            return False
        key = self.key(alert)
        self.counts[alert["target"]] = self.counts.get(alert["target"], 0) + 1
        self.sent[key] = alert["text"]
        return True

    def feedback(self, target, decision_id, verdict):
        if verdict == "not_a_conflict":
            self.suppressed.add((target, decision_id))
