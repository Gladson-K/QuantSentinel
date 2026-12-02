import hashlib
import hmac
import http.client
import json
import os
import tempfile
import unittest

from schemas import Decision
from store import Store

from v4_impl.ci import run_ci
from v4_impl.guards import evaluate, parse_guards
from v4_impl.notifier import InMemorySink, Notifier
from v4_impl.policy import PolicyConfig, PolicyEngine
from v4_impl.retrieval import QueryBuilder, Retriever
from v4_impl.scorer import AlertBuilder
from v4_impl.webhook import make_server

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


class V4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "v4.db"))
        self.store.upsert_decision(
            Decision(
                statement="We will deploy the orders service every Friday.",
                source="github", date="2026-01-10", scope="orders",
            )
        )

    def test_guard_parser_and_evaluator(self):
        with open(os.path.join(FIXTURES, "guards.yml"), encoding="utf-8") as handle:
            guards = parse_guards(handle.read())
        self.assertEqual(len(guards), 2)
        changes = [
            {"path": "service.py", "content": "we use mongodb here"},
            {"path": "config.ini", "content": "rate_limit = 300"},
        ]
        violations = [item for guard in guards for item in evaluate(guard, changes)]
        self.assertEqual(len(violations), 2)
        self.assertIn("mongodb", violations[0]["reason"])

    def test_query_builder(self):
        diff = "+ We decided to use MongoDB.\n+++ header\n- old line\n+ rate_limit = 300\n"
        self.assertEqual(QueryBuilder().from_diff(diff), ["We decided to use MongoDB.", "rate_limit = 300"])
        self.assertEqual(len(QueryBuilder().from_message("first\n\nsecond")), 2)

    def test_retriever_and_conflict_alerts(self):
        retrieved = Retriever(self.store).retrieve("deploy the orders service on Fridays", scope="orders")
        self.assertGreater(len(retrieved), 0)
        alerts = AlertBuilder(self.store).build(
            "We agreed to stop deploying the orders service on Fridays.", "pr:7", scope="orders"
        )
        self.assertTrue(alerts)
        self.assertEqual(alerts[0]["severity"], "warn")
        self.assertEqual(alerts[0]["source"], "github")

    def test_guard_alerts(self):
        with open(os.path.join(FIXTURES, "guards.yml"), encoding="utf-8") as handle:
            guards = parse_guards(handle.read())
        alerts = AlertBuilder(self.store).guard_alerts(
            guards, [{"path": "service.py", "content": "mongodb"}], "pr:7"
        )
        self.assertTrue(any(alert["severity"] == "block" for alert in alerts))

    def test_policy(self):
        policy = PolicyEngine(PolicyConfig(max_per_target=2))
        alert = {"target": "pr:7", "decision_id": "d1", "severity": "warn", "text": "related"}
        self.assertFalse(policy.allow(alert, hour=23))
        self.assertTrue(policy.allow(alert, hour=10))
        policy.record(alert, hour=10)
        self.assertFalse(policy.allow(alert, hour=10))
        policy.feedback("pr:7", "d1", "not_a_conflict")
        self.assertFalse(policy.allow({**alert, "text": "changed"}, hour=10))

    def test_notifier_redaction(self):
        sink = InMemorySink()
        notifier = Notifier([sink], PolicyEngine(), visible_sources={"github"})
        alert = {"target": "pr:7", "decision_id": "d1", "severity": "warn",
                 "text": "secret text", "source": "slack"}
        sent = notifier.emit([alert], hour=10)
        self.assertEqual(sent[0]["text"], "[restricted decision]")
        self.assertEqual(sink.messages[0]["text"], "[restricted decision]")

    def test_webhook_signature_and_endpoints(self):
        policy = PolicyEngine()
        server, thread = make_server(
            "test-secret", lambda payload: ["alert"], policy, lambda text: ["hint"]
        )
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        body = json.dumps({"number": 7}).encode()
        signature = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
        connection.request("POST", "/webhook/github", body, {"X-Hub-Signature-256": signature})
        response = connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(json.loads(response.read())["alerts"], ["alert"])
        connection.request("POST", "/webhook/github", body, {"X-Hub-Signature-256": "sha256=bad"})
        rejected = connection.getresponse()
        self.assertEqual(rejected.status, 401)
        rejected.read()
        connection.request("GET", "/hints?text=orders")
        self.assertEqual(json.loads(connection.getresponse().read())["hints"], ["hint"])
        connection.request("POST", "/feedback", json.dumps(
            {"target": "pr:7", "decision_id": "d1", "verdict": "not_a_conflict"}
        ).encode())
        self.assertEqual(connection.getresponse().status, 200)
        self.assertIn(("pr:7", "d1"), policy.suppressed)
        connection.close()

    def test_ci_dry_run_and_block(self):
        guards = os.path.join(FIXTURES, "guards.yml")
        changes = [{"path": "service.py", "content": "use mongodb"}]
        result = run_ci(guards, changes, dry_run=True)
        self.assertEqual(result["blocking"], 1)
        with self.assertRaises(SystemExit):
            run_ci(guards, changes, dry_run=False)


if __name__ == "__main__":
    unittest.main()
