import datetime
import os
import tempfile
import unittest

from .assumptions import extract_assumptions, rationale_card, validate_span
from .impact import affected_owners, backtest, blast_radius, broken_assumptions
from .monitors import evaluate, run_monitor
from .store import Store


class V6Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "v6.db"))
        self.store.add_workspace("ws-1", "Engineering")
        self.store.add_user("alice", "Alice")
        self.store.set_role("ws-1", "alice", "admin")

    def decision(self, title, statement, date="2026-01-01", review_by=None, status="accepted"):
        return self.store.create_decision(
            "ws-1", title, statement, "alice", "alice", date=date,
            review_by=review_by, status=status,
        )

    def test_assumption_extraction_and_evidence(self):
        statement = "We use Postgres. We assume traffic stays under 1k rps. Revisit if traffic exceeds it."
        extracted = extract_assumptions(statement)
        self.assertEqual(len(extracted), 2)
        for item in extracted:
            self.assertEqual(validate_span(statement, item["evidence_start"], item["evidence_end"]),
                             statement[item["evidence_start"]:item["evidence_end"]])
        decision_id = self.decision("DB", statement)
        for item in extracted:
            self.store.add_assumption(
                decision_id, item["text"], item["evidence_start"], item["evidence_end"]
            )
        self.assertEqual(len(self.store.list_assumptions(decision_id)), 2)
        with self.assertRaises(ValueError):
            self.store.add_assumption(decision_id, "bad", 0, len(statement) + 5)
        card = rationale_card(["Postgres", "MySQL"], ["cost", "ops"], ["vendor lock-in"],
                              ["security"], ["traffic exceeds 1k rps"])
        self.assertEqual(card["options"][0], "Postgres")
        self.assertEqual(card["revisit_if"], ["traffic exceeds 1k rps"])

    def test_edges_and_weighted_impact(self):
        a = self.decision("A", "Decision A")
        b = self.decision("B", "Decision B")
        c = self.decision("C", "Decision C")
        self.store.add_edge("ws-1", a, b, "depends_on", confidence=0.9)
        self.store.add_edge("ws-1", c, a, "depends_on", confidence=0.8)
        with self.assertRaises(ValueError):
            self.store.add_edge("ws-1", a, b, "unknown")
        with self.assertRaises(ValueError):
            self.store.add_edge("ws-1", a, b, "depends_on", confidence=1.5)
        impact = blast_radius(self.store, b)
        self.assertEqual([item["id"] for item in impact], [a, c])
        self.assertEqual(impact[0]["confidence"], 0.9)
        self.assertEqual(impact[1]["confidence"], 0.72)
        self.assertEqual(len(blast_radius(self.store, b, max_depth=1)), 1)
        self.assertEqual([item["id"] for item in blast_radius(self.store, b, min_confidence=0.75)], [a])
        self.assertEqual(affected_owners(self.store, b), ["alice"])

    def test_monitor_evaluation_and_unhealthy(self):
        decision_id = self.decision("Traffic", "We assume traffic stays under 1k rps.")
        assumption_id = self.store.add_assumption(decision_id, "traffic under 1k rps")
        monitor_id = self.store.add_monitor(
            "ws-1", assumption_id, "static", {"value": 1200}, 1000, comparator=">"
        )
        monitor = self.store.get_monitor(monitor_id)
        self.assertTrue(evaluate(monitor, 1200))
        self.assertFalse(evaluate(monitor, 800))
        result = run_monitor(self.store, monitor_id, value=1200)
        self.assertTrue(result["broken"])
        self.assertEqual(self.store.list_assumptions(decision_id)[0]["state"], "broken")
        self.assertFalse(run_monitor(self.store, monitor_id, value=800)["broken"])
        unhealthy = self.store.mark_monitor_unhealthy(monitor_id, "adapter timeout")
        self.assertFalse(unhealthy["healthy"])
        self.assertEqual(self.store.list_assumptions(decision_id)[0]["state"], "unknown")
        self.assertEqual(len(self.store.list_signals(monitor_id)), 2)

    def test_monitor_secret_and_http_blocked(self):
        decision_id = self.decision("Vendor", "We assume vendor X stays cheap.")
        assumption_id = self.store.add_assumption(decision_id, "vendor X stays cheap")
        with self.assertRaises(ValueError):
            self.store.add_monitor("ws-1", assumption_id, "static", {"password": "hunter2"}, 1)
        monitor_id = self.store.add_monitor(
            "ws-1", assumption_id, "http", {"url": "http://example.invalid"}, 1
        )
        result = run_monitor(self.store, monitor_id)
        self.assertFalse(result["healthy"])
        self.assertIn("disabled", result["detail"])
        self.assertFalse(self.store.get_monitor(monitor_id)["healthy"])

    def test_staleness_and_backtest(self):
        old = self.decision("Old", "We assume the old plan holds.", date="2025-01-01",
                            review_by="2026-01-01")
        newer = self.decision("New", "A newer decision.", date="2026-06-01", status="proposed")
        self.store.add_edge("ws-1", newer, old, "depends_on")
        assumption_id = self.store.add_assumption(old, "old plan holds")
        self.store.set_assumption_state(assumption_id, "broken")
        score = self.store.staleness_score(old, today=datetime.date(2026, 12, 2))
        self.assertGreater(score, 0.8)
        self.assertLessEqual(score, 1.0)
        self.assertEqual([item["id"] for item in broken_assumptions(self.store, old)], [assumption_id])
        result = backtest(self.store, [old, newer])
        self.assertEqual(result["cases"], 2)
        self.assertEqual(result["predicted"], 2)
        self.assertEqual(result["recall"], 1.0)


if __name__ == "__main__":
    unittest.main()
