import datetime
import json
import os
import tempfile
import time
import unittest

from v5_impl.lifecycle import transition

from .clusters import cluster_decisions, heatmap
from .dashboard import build_dashboard, executive_digest, render_report
from .metrics import DEFINITIONS, METRICS_VERSION, compute_metrics, run_snapshot
from .outcomes import outcome_breakdown, tag_outcome
from .privacy import (
    check_group_size,
    privacy_manifest,
    status_summary,
    suppress_small_groups,
)
from .store import Store

TODAY = datetime.date(2026, 12, 2)


class V7Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "v7.db"))
        self.store.add_workspace("ws-1", "Engineering")
        self.store.add_user("alice", "Alice")
        self.store.set_role("ws-1", "alice", "admin")

        self.d1 = self.decision("Database strategy", "We decided to use PostgreSQL for the primary store.")
        self.d2 = self.decision("Database alternative", "We decided to use MySQL for the primary store.")
        self.d3 = self.decision(
            "Caching strategy", "We decided to use Redis for the cache layer and assume 1k rps.",
            date="2025-01-01", review_by="2025-06-01",
        )
        self.d4 = self.decision("Caching strategy alternative", "We decided to use Memcached for the cache layer.")

        transition(self.store, self.d1, "accepted", "alice")
        transition(self.store, self.d2, "accepted", "alice")
        transition(self.store, self.d2, "reversed", "alice")
        assumption_id = self.store.add_assumption(self.d3, "traffic stays under 1k rps")
        self.store.set_assumption_state(assumption_id, "broken")
        self.store.add_edge("ws-1", self.d1, self.d2, "conflicts_with", confidence=0.8)
        tag_outcome(self.store, self.d1, "worked")
        tag_outcome(self.store, self.d2, "failed")
        tag_outcome(self.store, self.d3, "mixed")

    def decision(self, title, statement, date="2026-01-01", review_by="2026-06-01"):
        return self.store.create_decision(
            "ws-1", title, statement, "alice", "alice", date=date, review_by=review_by
        )

    def test_metrics_definitions_and_values(self):
        metrics = compute_metrics(self.store, "ws-1", today=TODAY)
        self.assertEqual(metrics["metrics_version"], METRICS_VERSION)
        self.assertEqual(metrics["decisions"], 4)
        self.assertGreaterEqual(metrics["velocity_days"], 0)
        self.assertEqual(metrics["reversal_rate"], 0.25)
        self.assertEqual(metrics["re_litigation"], 2)
        self.assertEqual(metrics["conflict_rate"], 0.25)
        self.assertGreaterEqual(metrics["stale_backlog"], 1)
        self.assertEqual(metrics["ownership_coverage"], 1.0)
        self.assertGreaterEqual(metrics["decision_debt"], 2)
        self.assertGreaterEqual(metrics["quality_score"], 0.0)
        self.assertLessEqual(metrics["quality_score"], 1.0)
        names = {item["name"] for item in DEFINITIONS}
        self.assertIn("reversal_rate", names)
        self.assertIn("decision_debt", names)

    def test_snapshot_dashboard_and_report(self):
        run_snapshot(self.store, "ws-1", day="2026-12-02", today=TODAY)
        snapshots = self.store.list_snapshots("ws-1")
        self.assertEqual(len(snapshots), 1)
        dashboard = build_dashboard(self.store, "ws-1", today=TODAY)
        self.assertEqual(dashboard["trend"][0]["day"], "2026-12-02")
        self.assertFalse(dashboard["privacy"]["individual_rankings"])
        started = time.monotonic()
        report = render_report(self.store, "ws-1", today=TODAY)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 5.0)
        self.assertEqual(json.loads(report)["workspace_id"], "ws-1")
        digest = executive_digest(self.store, "ws-1", today=TODAY)
        self.assertIn("decisions", digest["headline"])

    def test_outcome_tagging(self):
        breakdown = outcome_breakdown(self.store, "ws-1")
        self.assertEqual(breakdown["worked"], 1)
        self.assertEqual(breakdown["mixed"], 1)
        self.assertEqual(breakdown["failed"], 1)
        self.assertEqual(breakdown["untagged"], 1)
        with self.assertRaises(ValueError):
            tag_outcome(self.store, self.d4, "excellent")
        tag_outcome(self.store, self.d4, "worked")
        self.assertEqual(outcome_breakdown(self.store, "ws-1")["worked"], 2)

    def test_clustering_stability_and_heatmap(self):
        decisions = self.store.list_decisions("ws-1")
        first = cluster_decisions(decisions)
        second = cluster_decisions(decisions)
        self.assertEqual([item["cluster_id"] for item in first],
                         [item["cluster_id"] for item in second])
        self.assertEqual(len([item for item in first if item["size"] > 1]), 2)
        grid = heatmap(decisions)
        database = [label for label in grid if "database" in label]
        caching = [label for label in grid if "cache" in label]
        self.assertTrue(database)
        self.assertTrue(caching)
        self.assertEqual(sum(grid[database[0]].values()), 2)
        self.assertEqual(sum(grid[caching[0]].values()), 2)
        self.assertEqual(status_summary(decisions)["reversed"], 1)

    def test_privacy_guards(self):
        self.assertFalse(check_group_size(2))
        self.assertTrue(check_group_size(3))
        self.assertEqual(suppress_small_groups({"small": 2, "ok": 3}), {"ok": 3})
        manifest = privacy_manifest()
        self.assertEqual(manifest["mode"], "aggregate_only")
        self.assertFalse(manifest["individual_rankings"])


if __name__ == "__main__":
    unittest.main()
