import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse


def verify_signature(body, secret, header):
    if not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


class GuardRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        return

    def respond(self, status, payload):
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        path = urlparse(self.path).path
        if path == "/webhook/github":
            if not verify_signature(body, self.server.secret, self.headers.get("X-Hub-Signature-256")):
                return self.respond(401, {"error": "bad signature"})
            payload = json.loads(body)
            return self.respond(200, {"alerts": self.server.processor(payload)})
        if path == "/feedback":
            payload = json.loads(body)
            self.server.policy.feedback(payload["target"], payload["decision_id"], payload["verdict"])
            return self.respond(200, {"ok": True})
        return self.respond(404, {"error": "not found"})

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/hints":
            text = parse_qs(parsed.query).get("text", [""])[0]
            return self.respond(200, {"hints": self.server.hints(text)})
        return self.respond(404, {"error": "not found"})


def make_server(secret, processor, policy, hints, host="127.0.0.1"):
    server = ThreadingHTTPServer((host, 0), GuardRequestHandler)
    server.secret = secret
    server.processor = processor
    server.policy = policy
    server.hints = hints
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread
