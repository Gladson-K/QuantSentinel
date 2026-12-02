import argparse
import threading
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from v5_impl.api import ApiHandler as V5ApiHandler

from .ask import build_answer, build_draft, build_timeline, impact_report
from .store import Store


class AskHandler(V5ApiHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path, query = parsed.path, parse_qs(parsed.query)
        if path in {"/timeline", "/impact"}:
            try:
                workspace = query.get("workspace", [""])[0]
                if path == "/timeline":
                    return self.respond(200, build_timeline(self.server.store, self.user(), workspace))
                target = query.get("id", [""])[0]
                return self.respond(
                    200, impact_report(self.server.store, self.user(), workspace, target)
                )
            except (PermissionError, KeyError, ValueError, OSError, TypeError) as error:
                return self.handle_error(error)
        return super().do_GET()

    def do_POST(self):
        path = urlparse(self.path).path
        if path in {"/ask", "/draft"}:
            try:
                payload = self.body()
                workspace = payload.get("workspace_id", "")
                if path == "/ask":
                    answer = build_answer(
                        self.server.store, self.user(), workspace, payload.get("question", "")
                    )
                else:
                    answer = build_draft(
                        self.server.store, self.user(), workspace,
                        payload.get("topic", payload.get("question", "")),
                    )
                return self.respond(200, answer)
            except (PermissionError, KeyError, ValueError, OSError, TypeError) as error:
                return self.handle_error(error)
        return super().do_POST()


def make_server(store, host="127.0.0.1", port=0):
    server = ThreadingHTTPServer((host, port), AskHandler)
    server.store = store
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    server.thread = thread
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="DecisionGraph Ask API")
    parser.add_argument("--db", default="decisions_v8.db")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--seed-demo", action="store_true")
    args = parser.parse_args(argv)
    store = Store(args.db)
    if args.seed_demo:
        from .demo import seed_demo
        seed_demo(store)
        print("seeded demo workspace")
    if not args.serve:
        print("use --serve to start the loopback API")
        return
    server = ThreadingHTTPServer(("127.0.0.1", args.port), AskHandler)
    server.store = store
    print(f"serving on 127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
