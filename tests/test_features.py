import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from jarvis import autostart, offline
from jarvis.app import App
from jarvis.backup import export_backup, import_backup
from jarvis.crypto import CryptoError
from jarvis.features.secretary import parse_ics
from jarvis.store import Store
from tests.test_core import Base, call, say

ROOT = Path(__file__).resolve().parent.parent
TEXT = ("Photosynthesis lets plants turn light energy into chemical energy. "
        "Chlorophyll in the chloroplast absorbs light energy for photosynthesis. "
        "My neighbour owns a bicycle which is painted a shade of green. ")


class Secretary(Base):
    def test_events_briefing_and_alerts(self):
        soon = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() + 600))
        self.ask(f"add event {soon} Physics viva")
        self.assertIn("Physics viva", self.ask("briefing")["reply"])
        due = self.store.pop_due()
        self.assertTrue(due[0]["title"].endswith("Physics viva"))
        self.assertEqual(self.store.pop_due(), [])
        self.assertTrue(self.ask("add event 2026-99-99 10:00 bad")["reply"].startswith("Error"))

    def test_ics_round_trip_without_duplicates(self):
        self.ask("add event 2027-01-05 09:30 Maths, paper; one")
        self.yes(self.ask("export calendar cal.ics"))
        text = (self.tools.root / "cal.ics").read_text()
        self.assertEqual(parse_ics(text)[0][0][0], "Maths, paper; one")
        self.assertIn("Imported 0", self.yes(self.ask("import calendar cal.ics"))["reply"])
        self.yes(self.ask("delete event 1"))
        self.assertIn("Imported 1", self.yes(self.ask("import calendar cal.ics"))["reply"])
        self.assertEqual(parse_ics("BEGIN:VEVENT\nDTSTART:20270101\nRRULE:FREQ=DAILY\nEND:VEVENT"), ([], 1))


class Study(Base):
    def test_pdf_and_docx(self):
        try:
            from reportlab.pdfgen import canvas
            import pypdf  # noqa: F401
        except ImportError:
            self.skipTest("needs reportlab and pypdf")
        pdf = canvas.Canvas(str(self.tools.root / "bio.pdf"))
        pdf.drawString(40, 700, "Mitochondria release energy from food in living cells.")
        pdf.save()
        self.assertIn("Mitochondria", self.tools.execute("doc_read", {"path": "bio.pdf"}))
        with zipfile.ZipFile(self.tools.root / "a.docx", "w") as z:
            z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/'
                       'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Osmosis</w:t></w:r></w:p>'
                       '</w:body></w:document>')
        self.assertEqual(self.tools.execute("doc_read", {"path": "a.docx"}), "Osmosis")
        (self.tools.root / "bad.pdf").write_text("not a pdf")
        self.assertTrue(self.ask("key points bad.pdf")["reply"].startswith("Error"))

    def test_key_points(self):
        (self.tools.root / "n.txt").write_text(TEXT)
        with mock.patch("jarvis.features.study.key_sentences.__defaults__", (2,)):
            out = self.ask("key points n.txt")["reply"]
        self.assertIn("Chlorophyll", out)
        self.assertNotIn("bicycle", out)

    def test_plan_and_progress(self):
        exam = date.today() + timedelta(days=6)
        self.ask(f"study plan {exam}: algebra, optics, waves")
        self.assertEqual(len(self.store.tasks()), 3)
        self.assertTrue(all(t["due"] > time.time() for t in self.store.tasks()))
        self.ask("done 1")
        self.assertIn("Study topics: 1/3", self.ask("progress")["reply"])
        self.assertTrue(self.ask("study plan 2001-01-01: x")["reply"].startswith("Error"))

    def test_ai_study_commands(self):
        (self.tools.root / "n.txt").write_text(TEXT)
        self.assertIn("needs an AI model", self.ask("summarize n.txt")["reply"])
        local = self.model()
        local.script = [say("SUMMARY")]
        self.assertEqual(self.ask("summarize n.txt")["reply"], "SUMMARY")
        self.assertIn("Chlorophyll", local.requests[0]["messages"][-1]["content"])

    def test_cloud_study_asks_first(self):
        (self.tools.root / "n.txt").write_text(TEXT)
        cloud = self.model(local=False)
        cloud.script = [say("QUIZ")]
        r = self.ask("quiz n.txt")
        self.assertEqual((r["approval"]["tool"], cloud.requests), ("doc_read", []))
        self.assertEqual(self.yes(r)["reply"], "QUIZ")


class Developer(Base):
    def test_create_test_and_commit(self):
        self.yes(self.ask("new project python demo"))
        self.assertIn("OK", self.yes(self.ask("test project demo"))["reply"])
        (self.tools.root / "demo" / "main.py").write_text("def greet(n):\n    return 'x'\n")
        self.assertIn("FAIL", self.yes(self.ask("test project demo"))["reply"])
        who = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@x", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@x"}
        if not shutil.which("git"):
            self.skipTest("no git")
        with mock.patch.dict(os.environ, who):
            self.yes(self.ask("git init demo"))
            self.yes(self.ask("git commit demo: first version"))
        self.assertIn("first version", self.yes(self.ask("git log demo"))["reply"])

    def test_bad_project_names(self):
        for name in ("../x", "a/b"):
            self.assertTrue(self.yes(self.ask(f"new project web {name}"))["reply"].startswith("Error"))

    def test_close_app(self):
        try:
            import psutil  # noqa: F401
        except ImportError:
            self.skipTest("needs psutil")
        with mock.patch("psutil.process_iter") as procs:
            fake = mock.Mock(pid=1234567, info={"name": "Demo.exe"})
            procs.return_value = [fake]
            self.assertIn("Asked 1", self.yes(self.ask("close app demo"))["reply"])
            fake.terminate.assert_called_once()


class Automation(Base):
    def test_workflow_with_approval_in_middle(self):
        self.yes(self.ask("create workflow Start Day: add task one; write file w.txt: hi; tasks"))
        r = self.ask("Jarvis start day")
        self.assertEqual(r["approval"]["tool"], "file_write")
        reply = self.yes(r)["reply"]
        self.assertIn("Added task", reply)
        self.assertIn("#1 one", reply)

    def test_denial_stops_workflow(self):
        self.yes(self.ask("create workflow w: write file w.txt: hi; add task never"))
        self.yes(self.ask("w"), allow=False)
        self.assertEqual(self.store.tasks(), [])

    def test_rejects_recursion_and_free_text(self):
        for steps in ("workflows", "make me rich"):
            self.assertTrue(self.yes(self.ask(f"create workflow x: {steps}"))["reply"].startswith("Error"))

    def test_insights(self):
        for _ in range(3):
            self.ask("tasks")
            self.ask("read file missing.txt")
        out = self.ask("insights")["reply"]
        self.assertIn("file_read failed 3", out)
        self.assertIn("You typed 'tasks' 3 times", out)

    def test_custom_wake_word(self):
        offline.set_wake_words(["friday"])
        try:
            self.assertEqual(offline.parse("hey friday tasks")[0], "task_list")
        finally:
            offline.set_wake_words(["jarvis"])


class MCP(unittest.TestCase):
    def test_tools_require_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "config.json").write_text(json.dumps({
                "workspace": str(home / "ws"), "providers": [], "mcp_servers": [
                    {"name": "calc", "command": [sys.executable, str(ROOT / "tests/fake_mcp.py")]},
                    {"name": "broken", "command": ["no-such-program"]}]}))
            app = App(home)
            try:
                tool = app.brain.tools.tools["mcp_calc_add"]
                self.assertTrue(tool.sensitive)
                self.assertEqual(app.brain.tools.execute(tool.name, {"a": 2, "b": 3}), "5")
                self.assertIn("broken", app.problems[0])
            finally:
                app.close()


class Encryption(unittest.TestCase):
    def test_encrypts_existing_data_and_backup_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "j.db"
            store = Store(db)
            store.add_memory("PLAINWORD memory")
            conv = store.new_conversation()
            store.add_message(conv, "user", "PLAINWORD chat")
            store.close()
            store = Store(db, "long passphrase")
            self.assertNotIn(b"PLAINWORD", db.read_bytes())
            self.assertEqual(len(store.memories("plainword")), 1)
            self.assertEqual(len(store.conversations("plainword")), 1)
            store.add_task("PLAINWORD task")
            self.assertNotIn(b"PLAINWORD", db.read_bytes())
            backup = Path(tmp) / "b.json"
            export_backup(store, backup, "backup secret")
            store.close()
            self.assertNotIn(b"PLAINWORD", backup.read_bytes())
            for wrong in ("", "wrong passphrase"):
                with self.assertRaises(CryptoError):
                    Store(db, wrong)
            other = Store(Path(tmp) / "other.db")
            with self.assertRaises(CryptoError):
                import_backup(other, backup, "not the secret")
            self.assertEqual(import_backup(other, backup, "backup secret"), 2)
            self.assertEqual(import_backup(other, backup, "backup secret"), 0)
            other.close()


class Release(Base):
    def test_capture_endpoint_logic(self):
        from PIL import Image, ImageDraw, ImageFont
        from jarvis.features.vision import analyse_capture
        if not shutil.which("tesseract"):
            self.skipTest("no tesseract")
        img = Image.new("RGB", (800, 120), "white")
        ImageDraw.Draw(img).text((20, 20), "Error: file not found", fill="black",
                                 font=ImageFont.load_default(size=48))
        buffer = io.BytesIO()
        img.save(buffer, "PNG")
        url = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
        self.assertIn("Possible errors", analyse_capture(self.tools, url))
        with self.assertRaises(ValueError):
            analyse_capture(self.tools, "data:image/png;base64,aGVsbG8=")

    def test_autostart_entries(self):
        for system in ("Linux", "Darwin", "Windows"):
            path, content = autostart.entry(system, Path("/h"), "python.exe", Path("/a & b"))
            self.assertIn("--no-browser", content)
        import plistlib
        plistlib.loads(autostart.entry("Darwin", Path("/h"), "py", Path("/a & b"))[1].encode())

    def test_single_file_build_runs(self):
        subprocess.run([sys.executable, str(ROOT / "build.py")], check=True, capture_output=True)
        env = {**os.environ, "JARVIS_HOME": str(self.home / "h"), "HOME": str(self.home),
               "USERPROFILE": str(self.home)}
        done = subprocess.run([sys.executable, str(ROOT / "dist/jarvis.pyz"), "--cli"], env=env,
                              input="help\nexit\n", capture_output=True, text=True, timeout=30,
                              cwd=self.home)
        self.assertIn("Offline commands", done.stdout, done.stderr)


if __name__ == "__main__":
    unittest.main()
