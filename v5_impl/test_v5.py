import http.client
import json
import os
import tempfile
import unittest

from .api import make_server
from .lifecycle import supersede, transition
from .notifications import Preferences, notify, weekly_digest
from .rbac import can, require
from .store import Store


class V5Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(os.path.join(self.tmp.name, "v5.db"))
        self.store.add_workspace("ws-1", "Engineering")
        self.store.add_workspace("ws-2", "Finance")
        for user in ("alice", "bob", "carol"):
            self.store.add_user(user, user)
        self.store.set_role("ws-1", "alice", "admin")
        self.store.set_role("ws-1", "bob", "editor")
        self.store.set_role("ws-1", "carol", "viewer")

    def seeded(self, status="proposed"):
        return self.store.create_decision(
            "ws-1", "Database choice", "We decided to use PostgreSQL.", "alice", "alice", status=status
        )

    def test_schema_and_rbac(self):
        self.assertEqual(self.store.version(), "5")
        self.assertTrue(can(self.store, "bob", "ws-1", "create"))
        self.assertFalse(can(self.store, "carol", "ws-1", "create"))
        with self.assertRaises(PermissionError):
            require(self.store, "carol", "ws-1", "transition")

    def test_lifecycle_and_audit(self):
        decision_id = self.seeded()
        result = transition(self.store, decision_id, "accepted", "alice")
        self.assertEqual(result["status"], "accepted")
        with self.assertRaises(ValueError):
            transition(self.store, decision_id, "proposed", "alice")
        with self.assertRaises(PermissionError):
            transition(self.store, decision_id, "expired", "carol")
        events = self.store.list_audit("ws-1")
        self.assertTrue(any(event["action"] == "transition" for event in events))

    def test_supersession(self):
        old_id = self.seeded("accepted")
        new_id = self.store.create_decision(
            "ws-1", "New database", "We decided to use MongoDB.", "bob", "bob", status="accepted"
        )
        supersede(self.store, old_id, new_id, "alice")
        self.assertEqual(self.store.get_decision(old_id)["status"], "superseded")
        self.assertEqual(self.store.get_decision(new_id)["supersedes"], old_id)

    def request(self, server, method, path, user="alice", payload=None):
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        headers = {"X-User": user}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        status = response.status
        content = response.read()
        connection.close()
        if not content:
            return status, {}
        try:
            return status, json.loads(content)
        except ValueError:
            return status, content.decode("utf-8")

    def test_api_crud(self):
        server, thread = make_server(self.store)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        status, created = self.request(server, "POST", "/decisions", payload={
            "workspace_id": "ws-1", "title": "Cache", "statement": "We decided to use Redis.",
            "owner": "alice", "review_by": "2026-09-01",
        })
        self.assertEqual(status, 201)
        decision_id = created["id"]
        status, listing = self.request(server, "GET", "/decisions?workspace=ws-1")
        self.assertEqual(status, 200)
        self.assertEqual(len(listing["decisions"]), 1)
        status, _ = self.request(server, "POST", f"/decisions/{decision_id}/transition",
                                 payload={"status": "accepted"})
        self.assertEqual(status, 200)
        status, graph = self.request(server, "GET", f"/decisions/{decision_id}/graph?workspace=ws-1")
        self.assertEqual(status, 200)
        self.assertEqual(len(graph["nodes"]), 1)
        status, audit = self.request(server, "GET", "/audit?workspace=ws-1")
        self.assertEqual(status, 200)
        self.assertTrue(any(event["action"] == "transition" for event in audit["events"]))

    def test_api_permissions(self):
        server, thread = make_server(self.store)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        payload = {"workspace_id": "ws-1", "title": "X", "statement": "We decided to use X."}
        self.assertEqual(self.request(server, "POST", "/decisions", user="carol", payload=payload)[0], 403)
        self.assertEqual(self.request(server, "GET", "/decisions?workspace=ws-2")[0], 403)

    def test_spa_served(self):
        server, thread = make_server(self.store)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        status, body = self.request(server, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("DecisionGraph", body)
        self.assertIn("Decision feed", body)

    def test_digest_views_and_notifications(self):
        decision_id = self.seeded("accepted")
        self.store.subscribe("ws-1", "alice", decision_id)
        self.store.save_view("ws-1", "accepted", {"status": "accepted"})
        digest = weekly_digest(self.store, "ws-1", "alice")
        self.assertEqual(digest["accepted"], 1)
        self.assertEqual(digest["subscribed"], [decision_id])
        self.assertEqual(len(self.store.list_views("ws-1")), 1)
        preferences = Preferences()
        decision = self.store.get_decision(decision_id)
        self.assertIsNotNone(notify(preferences, "alice", decision))
        preferences.mute("alice", decision_id)
        self.assertIsNone(notify(preferences, "alice", decision))


if __name__ == "__main__":
    unittest.main()
