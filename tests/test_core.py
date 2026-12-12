"""Unit, integration and failure tests. The AI server here is a local FAKE."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from jarvis import offline
from jarvis.app import App
from jarvis.capabilities import registry
from jarvis.providers import Provider, ProviderError, Router
from jarvis.server import make_server


class FakeModel:
    """Minimal OpenAI-style endpoint that replays scripted messages."""
    def __init__(self):
        self.script, self.requests = [], []
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                fake.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                message = fake.script.pop(0) if fake.script else None
                body = json.dumps({"choices": [{"message": message}]} if message else {}).encode()
                self.send_response(200 if message else 500)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def say(text):
    return {"role": "assistant", "content": text}


def call(name, **args):
    return {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function",
         "function": {"name": name, "arguments": json.dumps(args)}}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        home = Path(self.tmp.name)
        (home / "config.json").write_text(json.dumps(
            {"workspace": str(home / "ws"), "providers": []}))
        self.home = home
        self.app = App(home)
        self.brain, self.store, self.tools = self.app.brain, self.app.store, self.app.brain.tools
        self.conv = self.store.new_conversation()
        self.fakes = []

    def tearDown(self):
        for f in self.fakes:
            f.close()
        self.app.close()
        self.tmp.cleanup()

    def model(self, local=True):
        fake = FakeModel()
        self.fakes.append(fake)
        p = Provider({"name": f"fake{len(self.fakes)}", "base_url": fake.url,
                      "model": "m", "local": local})
        p.local = local  # lets a test stand in for a cloud provider
        self.brain.router.providers.append(p)
        return fake

    def ask(self, text):
        return self.brain.handle(self.conv, text)

    def yes(self, result, allow=True):
        return self.brain.approve(result["approval"]["token"], allow)


class Offline(Base):
    def test_parser(self):
        cases = {"Hey Jarvis, time kya hua hai?": "current_time",
                 "jarvis yaad rakho ke mujhe chai pasand hai": "memory_add",
                 "kya yaad hai": "memory_search", "mere tasks dikhao": "task_list",
                 "10 minute baad paani peena yaad dilana": "reminder_add",
                 "files dikhao": "file_list"}
        for text, tool in cases.items():
            self.assertEqual(offline.parse(text)[0], tool, text)
        self.assertIsNone(offline.parse("explain recursion"))
        self.assertEqual(offline.parse("write file a.txt: hi.")[1]["content"], "hi.")

    def test_memory_lifecycle_needs_approval(self):
        r = self.ask("remember I like tea")
        self.assertEqual(self.store.memories(), [])
        self.yes(r)
        mid = self.store.memories("tea")[0]["id"]
        self.assertTrue(self.store.edit_memory(mid, "I like coffee"))
        self.assertIn("coffee", self.ask("memories")["reply"])
        self.yes(self.ask(f"forget {mid}"))
        self.assertEqual(self.store.memories(), [])

    def test_audit_omits_personal_text(self):
        self.yes(self.ask("remember my PIN hint is mango"))
        self.assertNotIn("mango", json.dumps(self.store.audit()))

    def test_search_treats_wildcards_literally(self):
        self.store.add_memory("abc")
        self.assertEqual(self.store.memories("%"), [])

    def test_tasks_and_reminders(self):
        self.ask("add task revise physics")
        self.ask("remind me in 5 minutes to stretch")
        self.assertEqual(len(self.store.tasks()), 2)
        self.assertEqual(self.store.pop_due(), [])
        self.assertEqual([t["title"] for t in self.store.pop_due(time.time() + 400)], ["stretch"])
        self.assertEqual(self.store.pop_due(time.time() + 400), [])
        self.assertIn("done", self.ask("done 1")["reply"])

    def test_history_search(self):
        self.ask("add task buy milk")
        self.assertEqual(len(self.store.conversations("milk")), 1)
        self.assertEqual(self.store.conversations("zebra"), [])


class Files(Base):
    def test_write_read_delete_is_recoverable(self):
        self.yes(self.ask("write file notes/a.txt: hello"))
        self.assertEqual(self.ask("read file notes/a.txt")["reply"], "hello")
        self.yes(self.ask("write file notes/a.txt: changed"))
        self.yes(self.ask("delete file notes/a.txt"))
        kept = sorted(p.read_text() for p in (self.tools.root / ".trash").iterdir())
        self.assertEqual(kept, ["changed", "hello"])

    def test_cannot_leave_workspace(self):
        for path in ("../config.json", "/etc/hostname"):
            self.assertIn("outside", self.ask(f"read file {path}")["reply"])
        try:
            (self.tools.root / "link").symlink_to(self.home)
        except OSError:
            return  # Windows may not allow creating links
        self.assertIn("outside", self.ask("read file link/config.json")["reply"])

    def test_denied_and_replayed_approvals(self):
        r = self.ask("write file x.txt: hi")
        self.yes(r, allow=False)
        self.assertFalse((self.tools.root / "x.txt").exists())
        self.assertIn("no longer pending", self.yes(r)["reply"])
        self.assertIn("denied", [a["outcome"] for a in self.store.audit()])

    def test_command_runs_without_shell_and_without_secrets(self):
        os.environ["GROQ_API_KEY"] = "sk-test"
        self.tools.secret_env = {"GROQ_API_KEY"}
        (self.tools.root / "env.py").write_text("import os, sys\n"
            "print(os.environ.get('GROQ_API_KEY'), sys.argv[1:])")
        python = Path(sys.executable).as_posix()
        try:
            out = self.yes(self.ask(f'run "{python}" env.py a; echo b'))["reply"]
        finally:
            del os.environ["GROQ_API_KEY"]
        self.assertEqual(out, "None ['a;', 'echo', 'b']")
        self.assertTrue(self.yes(self.ask("run no-such-program"))["reply"].startswith("Error"))

    def test_ocr(self):
        import shutil
        from PIL import Image, ImageDraw, ImageFont
        if not shutil.which("tesseract"):
            self.skipTest("no tesseract")
        img = Image.new("RGB", (600, 120), "white")
        ImageDraw.Draw(img).text((20, 20), "HELLO JARVIS", fill="black",
                                 font=ImageFont.load_default(size=56))
        img.save(self.tools.root / "shot.png")
        self.assertIn("HELLO", self.ask("read image shot.png")["reply"])


class Models(Base):
    def test_no_model_is_reported_honestly(self):
        self.assertIn("No AI model is reachable", self.ask("explain gravity")["reply"])

    def test_fallback(self):
        self.model()  # empty script: returns HTTP 500
        self.model().script = [say("from backup")]
        self.assertEqual(self.ask("hello there")["reply"], "from backup")

    def test_malformed_and_unreachable(self):
        with self.assertRaises(ProviderError):
            Provider({"name": "x", "base_url": "http://127.0.0.1:9/v1", "model": "m"},
                     timeout=2).chat([], [])
        self.model().script = [call("nope"), say("recovered")]
        self.assertEqual(self.ask("hi")["reply"], "recovered")

    def test_tool_loop_and_approval(self):
        fake = self.model()
        fake.script = [call("file_write", path="m.txt", content="data"), say("saved it")]
        r = self.ask("make me a file")
        self.assertFalse((self.tools.root / "m.txt").exists())
        self.assertEqual(self.yes(r)["reply"], "saved it")
        self.assertEqual((self.tools.root / "m.txt").read_text(), "data")

    def test_step_limit(self):
        self.model().script = [call("current_time")] * 10
        self.assertIn("too many", self.ask("loop")["reply"])

    def test_cloud_gets_no_personal_data_by_default(self):
        self.store.add_memory("SECRET-MEMORY")
        (self.tools.root / "s.txt").write_text("SECRET-FILE")
        self.ask("read file s.txt")
        cloud = self.model(local=False)
        cloud.script = [say("ok")]
        self.ask("hello")
        self.assertNotIn("SECRET", json.dumps(cloud.requests))
        cloud.script = [call("file_read", path="s.txt"), say("done")]
        r = self.ask("read my file")
        self.assertEqual(r["approval"]["sends_to"], "fake1")
        self.yes(r, allow=False)
        self.assertNotIn("SECRET", json.dumps(cloud.requests))

    def test_local_private_data_never_falls_back_to_cloud(self):
        (self.tools.root / "s.txt").write_text("SECRET-FILE")
        local, cloud = self.model(), self.model(local=False)
        local.script = [call("file_read", path="s.txt")]  # then fails
        self.assertIn("failed", self.ask("summarise it")["reply"])
        self.assertEqual(cloud.requests, [])

    def test_routing_and_key_safety(self):
        a = Provider({"name": "a", "base_url": "https://x/v1", "model": "m", "local": True})
        b = Provider({"name": "b", "base_url": "https://y/v1", "model": "m", "tags": ["code"]})
        self.assertFalse(a.local)
        router = Router([a, b])
        self.assertEqual(router.order("fix this bug")[0].name, "b")
        self.assertEqual(router.order("hello")[0].name, "a")
        plain = Provider({"name": "c", "base_url": "http://example.com/v1", "model": "m",
                          "api_key_env": "PATH"})
        with self.assertRaisesRegex(ProviderError, "plain HTTP"):
            plain.chat([], [])


class Web(Base):
    def setUp(self):
        super().setUp()
        self.server = make_server(self.app, "tok", 0)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def req(self, path, body=None, headers=None):
        request = urllib.request.Request(
            self.url + path, body, {"X-Jarvis-Token": "tok", **(headers or {})})
        try:
            with urllib.request.urlopen(request) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_security(self):
        self.assertEqual(self.req("/api/state", headers={"X-Jarvis-Token": "bad"})[0], 403)
        self.assertEqual(self.req("/", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("/../config.json")[0], 404)
        self.assertEqual(self.req("/api/chat", b"not json")[0], 400)
        self.assertEqual(self.req("/api/chat", b"[]")[0], 400)

    def test_chat(self):
        status, body = self.req("/api/chat", json.dumps({"text": "add task x"}).encode())
        self.assertEqual(status, 200)
        self.assertIn("Added task", json.loads(body)["reply"])


class Capabilities(unittest.TestCase):
    def test_never_claims_android(self):
        for system in ("Windows", "Linux", "Darwin"):
            rows = {r["feature"]: r["status"] for r in registry(system)}
            self.assertEqual(rows["Android app"], "Requires additional native integration")


if __name__ == "__main__":
    unittest.main()
