"""Local web interface. Loopback only, token protected, no third-party assets."""
import hmac
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlsplit

from .capabilities import registry
from .features.vision import analyse_capture

STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}
MAX_BODY = 100_000
MAX_CAPTURE = 12_000_000


def make_server(app, token: str, port: int = 8765) -> ThreadingHTTPServer:
    brain, store = app.brain, app.store

    def state(query):
        conv = int(query.get("conv", ["0"])[0])
        return {
            "name": app.config["assistant_name"],
            "conversations": store.conversations(query.get("q", [""])[0]),
            "messages": store.messages(conv),
            "memories": store.memories(query.get("mq", [""])[0]),
            "tasks": store.tasks(), "audit": store.audit(30),
            "events": store.events(time.time() - 3600)[:20],
            "workflows": [w["name"] for w in store.workflows()],
            "wake": app.config["wake_words"][0], "encrypted": store.encrypted,
            "capabilities": registry(), "device": brain.tools.device_info(),
            "providers": [{"name": p.name, "model": p.model, "local": p.local}
                          for p in brain.router.providers],
        }

    def post(path, body):
        if path == "/api/chat":
            conv = int(body.get("conv") or 0) or store.new_conversation()
            return {"conv": conv, **brain.handle(conv, str(body["text"]))}
        if path == "/api/approve":
            return brain.approve(str(body["token"]), body.get("allow") is True)
        if path == "/api/memory/edit":
            ok = store.edit_memory(int(body["id"]), str(body["text"]))
            store.log("memory_edit", f"id={body['id']}", "ok" if ok else "not found")
            return {"ok": ok}
        if path == "/api/memory/delete":
            ok = store.delete_memory(int(body["id"]))
            store.log("memory_delete", f"id={body['id']}", "ok" if ok else "not found")
            return {"ok": ok}
        if path == "/api/task/done":
            return {"ok": store.finish_task(int(body["id"]))}
        if path == "/api/capture":
            conv = int(body.get("conv") or 0) or store.new_conversation()
            text = analyse_capture(brain.tools, str(body["image"]))
            store.add_message(conv, "user", "(shared a screen capture)", True)
            store.add_message(conv, "assistant", text, True)
            return {"conv": conv, "reply": text}
        if path == "/api/due":
            return {"due": store.pop_due()}
        return None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, data, kind="application/json"):
            payload = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _allowed(self, api):
            port = self.server.server_address[1]
            # Host check blocks DNS rebinding.
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return False
            given = self.headers.get("X-Jarvis-Token", "")
            return not api or hmac.compare_digest(given.encode(), token.encode())

        def do_GET(self):
            url = urlsplit(self.path)
            api = url.path.startswith("/api/")
            if not self._allowed(api):
                return self._send(403, {"error": "forbidden"})
            if url.path in STATIC:
                name, kind = STATIC[url.path]
                page = resources.files("jarvis").joinpath("web", name).read_bytes()
                return self._send(200, page, kind)
            if url.path == "/api/state":
                try:
                    return self._send(200, state(parse_qs(url.query)))
                except ValueError as exc:
                    return self._send(400, {"error": str(exc)})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._allowed(True):
                return self._send(403, {"error": "forbidden"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                limit = MAX_CAPTURE if self.path == "/api/capture" else MAX_BODY
                if not 0 <= length <= limit:
                    return self._send(413, {"error": "too large"})
                body = json.loads(self.rfile.read(length) or b"{}")
                result = post(urlsplit(self.path).path, body)
            except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                return self._send(400, {"error": f"bad request: {exc}"})
            self._send(*((404, {"error": "not found"}) if result is None else (200, result)))

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
