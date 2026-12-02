import http.client
import json
import os
import tempfile
import unittest

from v5_impl.lifecycle import transition
from v7_impl.outcomes import tag_outcome

from .access import visible_decisions
from .api import make_server
from .ask import build_answer, build_timeline, impact_report
from .evaluate import evaluate
from .intent import classify
from .retrieval import Retriever
from .store import Store
from .verifier import verify


class V8Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "v8.db"))
        self.store.add_workspace("ws-1", "Engineering")
        for user_id, role, group in (
            ("alice", "admin", "eng"),
            ("bob", "editor", "eng"),
            ("carol", "viewer", "eng"),
            ("dave", "editor", "finance"),
        ):
            self.store.add_user(user_id, user_id.title())
            self.store.set_role("ws-1", user_id, role)
            self.store.add_user_group(user_id, group)

        self.d1 = self.decision(
            "Database strategy",
            "We decided to use PostgreSQL for the primary store because it supports transactions.",
            "2026-01-01", ["eng"],
        )
        self.d2 = self.decision(
            "Database migration plan",
            "We decided to migrate the billing service to PostgreSQL first.",
            "2026-02-01", ["eng"], owner="bob",
        )
        self.d3 = self.decision(
            "Cache strategy",
            "We decided to use Redis for the cache layer.",
            "2026-03-01", ["eng"],
        )
        self.d4 = self.decision(
            "Finance budget",
            "We decided to use vendor X for the finance budget.",
            "2026-04-01", ["finance"],
        )
        self.store.add_edge("ws-1", self.d2, self.d1, "depends_on", confidence=0.9)
        self.store.add_edge("ws-1", self.d3, self.d1, "conflicts_with", confidence=0.6)
        assumption = self.store.add_assumption(self.d1, "Traffic stays under 1k rps")
        self.store.set_assumption_state(assumption, "broken")
        tag_outcome(self.store, self.d1, "worked")

    def decision(self, title, statement, date, groups, owner="alice"):
        decision_id = self.store.create_decision(
            "ws-1", title, statement, owner, "alice", date=date, review_by="2026-12-01"
        )
        transition(self.store, decision_id, "accepted", "alice")
        self.store.set_decision_acl(decision_id, groups)
        return decision_id

    def test_intent_and_acl_before_retrieval(self):
        self.assertEqual(classify("what happens if we reverse X"), "impact")
        self.assertEqual(classify("how did our strategy evolve"), "timeline")
        self.assertEqual(classify("draft a decision about X"), "draft")
        self.assertEqual(classify("why did we choose X"), "lookup")
        bob_ids = [item["id"] for item in visible_decisions(self.store, "bob", "ws-1")]
        dave_ids = [item["id"] for item in visible_decisions(self.store, "dave", "ws-1")]
        alice_ids = [item["id"] for item in visible_decisions(self.store, "alice", "ws-1")]
        self.assertNotIn(self.d4, bob_ids)
        self.assertEqual(dave_ids, [self.d4])
        self.assertEqual(len(alice_ids), 4)
        self.assertEqual(Retriever(self.store, "bob", "ws-1").search("finance budget vendor"), [])
        refused = build_answer(self.store, "bob", "ws-1", "finance budget vendor")
        self.assertTrue(refused["refused"])
        self.assertEqual(refused["claims"], [])
        allowed = build_answer(self.store, "dave", "ws-1", "finance budget vendor")
        self.assertFalse(allowed["refused"])
        self.assertEqual(allowed["claims"][0]["evidence_ids"], [self.d4])

    def test_lookup_and_citations(self):
        answer = build_answer(self.store, "alice", "ws-1", "why did we choose PostgreSQL database")
        self.assertFalse(answer["refused"])
        self.assertEqual(answer["intent"], "lookup")
        self.assertTrue(answer["claims"])
        all_ids = {self.d1, self.d2, self.d3, self.d4}
        for claim in answer["claims"]:
            self.assertTrue(set(claim["evidence_ids"]) <= all_ids)
        self.assertIn("AI-assisted", answer["ai_disclosure"])
        self.assertTrue(self.store.list_answers("ws-1"))

    def test_timeline_impact_and_draft(self):
        timeline = build_timeline(self.store, "bob", "ws-1")
        self.assertFalse(timeline["refused"])
        self.assertEqual(len(timeline["timeline"]), 3)
        self.assertNotIn(self.d4, timeline["timeline"])
        impact = build_answer(self.store, "alice", "ws-1",
                              "what happens if we reverse the Database strategy")
        self.assertEqual(impact["intent"], "impact")
        self.assertFalse(impact["refused"])
        self.assertIn("bob", impact["affected_owners"])
        self.assertTrue(impact["broken_assumptions"])
        draft = build_answer(self.store, "alice", "ws-1",
                             "draft a decision about database strategy")
        self.assertEqual(draft["intent"], "draft")
        self.assertFalse(draft["refused"])
        self.assertIn("Prior art", draft["draft"])
        self.assertIn("alice", draft["suggested_reviewers"])

    def test_impact_access_denied_and_verifier(self):
        denied = impact_report(self.store, "bob", "ws-1", self.d4)
        self.assertTrue(denied["refused"])
        kept = verify([
            {"text": "supported", "evidence_ids": [self.d1, "missing"]},
            {"text": "unsupported", "evidence_ids": ["missing"]},
        ], {self.d1})
        self.assertEqual(kept, [{"text": "supported", "evidence_ids": [self.d1]}])

    def test_evaluation_and_api(self):
        result = evaluate(self.store, "bob", "ws-1", [
            {"question": "why did we choose PostgreSQL database", "evidence_ids": [self.d1]},
            {"question": "how did our database strategy evolve", "evidence_ids": [self.d1]},
            {"question": "finance budget vendor", "refuse": True},
        ])
        self.assertEqual(result["citation_validity"], 1.0)
        self.assertEqual(result["refusal_precision"], 1.0)
        self.assertGreaterEqual(result["groundedness"], 0.6)

        server = make_server(self.store)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        status, response = self.request(server, "POST", "/ask", {
            "workspace_id": "ws-1", "question": "why did we choose PostgreSQL database",
        })
        self.assertEqual(status, 200)
        self.assertFalse(response["refused"])
        status, timeline = self.request(server, "GET", "/timeline?workspace=ws-1")
        self.assertEqual(status, 200)
        self.assertEqual(timeline["intent"], "timeline")
        status, impact = self.request(server, "GET", f"/impact?workspace=ws-1&id={self.d1}")
        self.assertEqual(status, 200)
        self.assertEqual(impact["target"], self.d1)
        status, draft = self.request(server, "POST", "/draft", {
            "workspace_id": "ws-1", "topic": "database strategy",
        })
        self.assertEqual(status, 200)
        self.assertIn("draft", draft)

    def request(self, server, method, path, payload=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        headers = {"X-User": "alice"}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        status = response.status
        content = response.read()
        connection.close()
        return status, json.loads(content) if content else {}


if __name__ == "__main__":
    unittest.main()
