import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .lifecycle import transition as do_transition
from .notifications import weekly_digest
from .rbac import require
from .store import Store
from .web import SPA_HTML, SPA_JS


class ApiHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def respond(self, status, payload, content_type="application/json"):
        body = payload.encode("utf-8") if isinstance(payload, str) else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw or b"{}")

    def user(self):
        return self.headers.get("X-User", "")

    def handle_error(self, error):
        if isinstance(error, PermissionError):
            return self.respond(403, {"error": str(error)})
        if isinstance(error, (KeyError, ValueError)):
            return self.respond(400, {"error": str(error)})
        return self.respond(500, {"error": "internal error"})

    def do_GET(self):
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        store = self.server.store
        try:
            if path == "/":
                return self.respond(200, SPA_HTML, "text/html")
            if path == "/app.js":
                return self.respond(200, SPA_JS, "application/javascript")
            if path == "/decisions":
                workspace = query.get("workspace", [""])[0]
                require(store, self.user(), workspace, "view")
                decisions = store.list_decisions(
                    workspace_id=workspace or None,
                    status=query.get("status", [None])[0],
                    query=query.get("q", [None])[0],
                )
                return self.respond(200, {"decisions": decisions})
            if path.startswith("/decisions/") and path.endswith("/graph"):
                decision_id = path.split("/")[2]
                decision = store.get_decision(decision_id)
                if not decision:
                    raise KeyError(decision_id)
                require(store, self.user(), decision["workspace_id"], "view")
                nodes = store.list_decisions(decision["workspace_id"])
                edges = [{"from": item["id"], "to": item["supersedes"], "kind": "supersedes"}
                         for item in nodes if item["supersedes"]]
                return self.respond(200, {"nodes": nodes, "edges": edges})
            if path == "/audit":
                workspace = query.get("workspace", [""])[0]
                require(store, self.user(), workspace, "view")
                return self.respond(200, {"events": store.list_audit(workspace or None)})
            if path == "/digest":
                workspace = query.get("workspace", [""])[0]
                require(store, self.user(), workspace, "view")
                return self.respond(200, weekly_digest(store, workspace, self.user()))
            if path == "/views":
                workspace = query.get("workspace", [""])[0]
                require(store, self.user(), workspace, "view")
                return self.respond(200, {"views": store.list_views(workspace)})
            if path == "/templates":
                workspace = query.get("workspace", [""])[0]
                require(store, self.user(), workspace, "view")
                return self.respond(200, {"templates": store.list_templates(workspace)})
            return self.respond(404, {"error": "not found"})
        except (PermissionError, KeyError, ValueError, OSError, TypeError) as error:
            return self.handle_error(error)

    def do_POST(self):
        path = urlparse(self.path).path
        store = self.server.store
        try:
            payload = self.body()
            if path == "/decisions":
                workspace = payload["workspace_id"]
                require(store, self.user(), workspace, "create")
                decision_id = store.create_decision(
                    workspace, payload["title"], payload["statement"],
                    payload.get("owner", self.user()), self.user(),
                    source=payload.get("source", "manual"), review_by=payload.get("review_by"),
                )
                return self.respond(201, {"id": decision_id})
            if path.startswith("/decisions/") and path.endswith("/transition"):
                decision_id = path.split("/")[2]
                decision = store.get_decision(decision_id)
                if not decision:
                    raise KeyError(decision_id)
                result = do_transition(store, decision_id, payload["status"], self.user())
                return self.respond(200, {"decision": result})
            if path.startswith("/conflicts/") and path.endswith("/resolve"):
                conflict_id = path.split("/")[2]
                workspace = payload["workspace_id"]
                require(store, self.user(), workspace, "resolve")
                store.add_audit(workspace, self.user(), "resolve", conflict_id, payload.get("reason", ""))
                return self.respond(200, {"ok": True})
            if path == "/comments":
                workspace = payload["workspace_id"]
                require(store, self.user(), workspace, "comment")
                store.add_comment(workspace, payload["decision_id"], self.user(), payload["text"])
                return self.respond(201, {"ok": True})
            if path == "/views":
                workspace = payload["workspace_id"]
                require(store, self.user(), workspace, "create")
                view_id = store.save_view(workspace, payload["name"], payload.get("query", {}))
                return self.respond(201, {"id": view_id})
            if path == "/subscriptions":
                workspace = payload["workspace_id"]
                require(store, self.user(), workspace, "view")
                store.subscribe(workspace, self.user(), payload["decision_id"])
                return self.respond(201, {"ok": True})
            return self.respond(404, {"error": "not found"})
        except (PermissionError, KeyError, ValueError, OSError, TypeError) as error:
            return self.handle_error(error)


def make_server(store, host="127.0.0.1", port=0):
    server = ThreadingHTTPServer((host, port), ApiHandler)
    server.store = store
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread


def main(argv=None):
    parser = argparse.ArgumentParser(description="DecisionGraph web API")
    parser.add_argument("--db", default="decisions_v5.db")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args(argv)
    store = Store(args.db)
    if not args.serve:
        print("use --serve to start the loopback API")
        return
    server = ThreadingHTTPServer(("127.0.0.1", args.port), ApiHandler)
    server.store = store
    print(f"serving on 127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
