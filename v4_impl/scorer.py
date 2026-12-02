from nli import HeuristicNLI

from .guards import evaluate_all
from .retrieval import Retriever


class ConflictScorer:
    def __init__(self, classifier=None):
        self.classifier = classifier or HeuristicNLI()

    def score(self, statement, retrieved):
        findings = []
        for decision, similarity in retrieved:
            verdict = self.classifier.classify(statement, decision.statement)
            if verdict.label == "contradiction":
                severity = "block" if similarity >= 0.8 else "warn"
            elif verdict.label == "entailment":
                severity = "info"
            else:
                continue
            findings.append(
                {
                    "kind": verdict.label,
                    "severity": severity,
                    "score": verdict.score,
                    "explanation": verdict.explanation,
                    "decision": decision,
                    "similarity": similarity,
                }
            )
        return findings


class AlertBuilder:
    def __init__(self, store=None):
        self.retriever = Retriever(store)
        self.scorer = ConflictScorer()

    def build(self, statement, target, scope=None):
        retrieved = self.retriever.retrieve(statement, scope=scope)
        alerts = []
        for finding in self.scorer.score(statement, retrieved):
            alerts.append(
                {
                    "target": target,
                    "kind": finding["kind"],
                    "severity": finding["severity"],
                    "text": f"Prior decision ({finding['decision'].date}): {finding['decision'].statement}",
                    "decision_id": finding["decision"].id,
                    "source": finding["decision"].source,
                    "explanation": finding["explanation"],
                }
            )
        return alerts

    def guard_alerts(self, guards, changes, target):
        alerts = []
        for guard, violation in evaluate_all(guards, changes):
            alerts.append(
                {
                    "target": target,
                    "kind": "guard_violation",
                    "severity": guard.severity,
                    "text": f"Guard {guard.id}: {violation['reason']} in {violation['path']}",
                    "decision_id": guard.decision_ref,
                    "source": "guard",
                    "explanation": violation["reason"],
                }
            )
        return alerts
