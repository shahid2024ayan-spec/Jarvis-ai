"""Tools JARVIS can execute. Risk level decides whether the user must approve."""
import os
import platform
import shlex
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .capabilities import registry

MAX_OUTPUT = 8000


def describe(args: dict, tool: str = "") -> str:
    """Audit-log text. Personal content is recorded by size only."""
    if tool.startswith("mcp_"):  # unknown argument meanings: record names only
        return ", ".join(args)
    return ", ".join(f"{k}=<{len(str(v))} chars>" if k in ("text", "content", "query", "topics", "steps", "title")
                     else f"{k}={str(v)[:120]}" for k, v in args.items())


@dataclass
class Tool:
    name: str
    description: str
    params: dict          # name -> description; all strings, all required
    func: Callable
    sensitive: bool = False   # changes something: always needs approval
    private: bool = False     # output is personal: approval before cloud use
    raw_schema: Optional[dict] = None   # external (MCP) tools pass arguments through

    def schema(self):
        parameters = self.raw_schema or {
            "type": "object", "required": list(self.params),
            "properties": {k: {"type": "string", "description": v} for k, v in self.params.items()}}
        return {"type": "function", "function": {
            "name": self.name, "description": self.description, "parameters": parameters}}


class Toolbox:
    def __init__(self, store, workspace: Path, secret_env=()):
        self.store = store
        self.root = Path(workspace).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.secret_env = set(secret_env)
        t = Tool
        from .features import automation, developer, secretary, study
        items = [
            t("current_time", "Current local date and time", {}, self.current_time),
            t("device_info", "OS, CPU, storage, RAM, battery", {}, self.device_info),
            t("capabilities", "What this assistant can and cannot do", {}, self.capability_list),
            t("memory_add", "Save a fact about the user", {"text": "fact"}, self.memory_add,
              sensitive=True, private=True),
            t("memory_search", "Search saved memories", {"query": "text, may be empty"},
              self.memory_search, private=True),
            t("memory_delete", "Delete a memory", {"id": "memory number"}, self.memory_delete,
              sensitive=True, private=True),
            t("task_add", "Add a task", {"title": "task"}, self.task_add, private=True),
            t("reminder_add", "Remind the user later",
              {"minutes": "minutes from now", "title": "what"}, self.reminder_add, private=True),
            t("task_list", "List open tasks", {}, self.task_list, private=True),
            t("task_done", "Complete a task", {"id": "task number"}, self.task_done, private=True),
            t("file_list", "List a workspace folder", {"path": "relative, '.' for root"},
              self.file_list, private=True),
            t("file_read", "Read a text file", {"path": "relative path"}, self.file_read,
              private=True),
            t("file_write", "Create or overwrite a text file",
              {"path": "relative path", "content": "full content"}, self.file_write,
              sensitive=True, private=True),
            t("file_delete", "Move a file to the workspace trash", {"path": "relative path"},
              self.file_delete, sensitive=True, private=True),
            t("ocr_image", "Extract text from an image in the workspace",
              {"path": "relative path"}, self.ocr_image, private=True),
            t("open_target", "Open a workspace file or an installed app",
              {"target": "file path or app name"}, self.open_target, sensitive=True),
            t("run_command", "Run a program in the workspace (no shell)",
              {"command": "e.g. git status"}, self.run_command, sensitive=True, private=True),
        ]
        self.tools = {x.name: x for x in items}
        for feature in (secretary, study, developer, automation):
            feature.register(self)

    def add(self, tool: Tool):
        self.tools[tool.name] = tool

    def execute(self, name: str, args: dict) -> str:
        """Run a tool. Callers are responsible for obtaining approval first."""
        tool = self.tools.get(name)
        if tool is None:
            return f"Error: unknown tool {name}"
        detail = describe(args, name)
        try:
            missing = [k for k in tool.params if k not in args]
            if missing:
                raise ValueError(f"missing argument: {', '.join(missing)}")
            if tool.raw_schema is None:
                args = {k: str(args[k]) for k in tool.params}
            result = tool.func(**args)
        except (OSError, ValueError, OverflowError, subprocess.SubprocessError) as exc:
            self.store.log(name, detail, "failed")
            return f"Error: {exc}"
        self.store.log(name, detail, "ok")
        return result

    def _path(self, rel: str) -> Path:
        path = (self.root / rel).resolve()
        if path != self.root and self.root not in path.parents:
            raise ValueError("path is outside the workspace")
        return path

    def current_time(self):
        return time.strftime("%A, %d %B %Y, %H:%M")

    def device_info(self):
        disk = shutil.disk_usage(self.root)
        lines = [f"System: {platform.system()} {platform.release()} ({platform.machine()})",
                 f"CPU cores: {os.cpu_count()}",
                 f"Storage free: {disk.free / 1e9:.1f} GB of {disk.total / 1e9:.1f} GB"]
        try:
            import psutil
        except ImportError:
            return "\n".join(lines + ["RAM and battery: install psutil to see these"])
        mem = psutil.virtual_memory()
        lines.append(f"RAM free: {mem.available / 1e9:.1f} GB of {mem.total / 1e9:.1f} GB")
        battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
        lines.append(f"Battery: {battery.percent:.0f}%" if battery else "Battery: not detected")
        return "\n".join(lines)

    def capability_list(self):
        return "\n".join(f"{r['feature']}: {r['status']}" for r in registry())

    def memory_add(self, text):
        if not text.strip():
            raise ValueError("nothing to remember")
        return f"Saved memory #{self.store.add_memory(text.strip())}."

    def memory_search(self, query):
        rows = self.store.memories(query)
        return "\n".join(f"#{r['id']} {r['text']}" for r in rows) or "No matching memories."

    def memory_delete(self, id):
        ok = self.store.delete_memory(int(id))
        return f"Deleted memory #{id}." if ok else f"No memory #{id}."

    def task_add(self, title):
        if not title.strip():
            raise ValueError("task needs a title")
        return f"Added task #{self.store.add_task(title.strip())}."

    def reminder_add(self, minutes, title):
        mins = float(minutes)
        if not 0 < mins <= 525600:
            raise ValueError("minutes must be between 0 and one year")
        tid = self.store.add_task(title.strip(), time.time() + mins * 60)
        return f"Reminder #{tid} set for {mins:g} minute(s) from now."

    def task_list(self):
        rows = self.store.tasks()
        return "\n".join(
            f"#{r['id']} {r['title']}" + (
                time.strftime(" (due %d %b %H:%M)", time.localtime(r["due"])) if r["due"] else "")
            for r in rows) or "No open tasks."

    def task_done(self, id):
        return f"Task #{id} done." if self.store.finish_task(int(id)) else f"No open task #{id}."

    def file_list(self, path):
        folder = self._path(path or ".")
        names = sorted(p.name + ("/" if p.is_dir() else "") for p in folder.iterdir())
        return "\n".join(names) or "(empty)"

    def file_read(self, path):
        with self._path(path).open("rb") as handle:
            data = handle.read(MAX_OUTPUT + 1)
        if b"\0" in data:
            raise ValueError("this is not a text file")
        note = "\n[truncated]" if len(data) > MAX_OUTPUT else ""
        return data[:MAX_OUTPUT].decode("utf-8", errors="replace") + note

    def file_write(self, path, content):
        target = self._path(path)
        if target.exists():
            self._trash(target, copy=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {path}."

    def _trash(self, target: Path, copy=False):
        trash = self.root / ".trash"
        trash.mkdir(exist_ok=True)
        dest = trash / f"{time.time_ns()}-{target.name}"
        (shutil.copy2 if copy else shutil.move)(target, dest)

    def file_delete(self, path):
        target = self._path(path)
        if not target.is_file():
            raise ValueError("only existing files can be deleted")
        self._trash(target)
        return f"Moved {path} to .trash (recoverable)."

    def ocr_image(self, path):
        image = self._path(path)
        if not image.is_file():
            raise ValueError("image not found")
        if not shutil.which("tesseract"):
            raise ValueError("Tesseract OCR is not installed")
        return self._run(["tesseract", str(image), "stdout"]) or "(no text found)"

    def open_target(self, target):
        path = self._path(target)
        system = platform.system()
        if system == "Windows":
            os.startfile(str(path) if path.exists() else target)
        elif system == "Darwin":
            self._run(["open", str(path)] if path.exists() else ["open", "-a", target])
        elif path.exists():
            self._run(["xdg-open", str(path)])
        else:
            program = shutil.which(target)
            if not program:
                raise ValueError(f"no app or file named {target}")
            subprocess.Popen([program], cwd=self.root, env=self._env())
        return f"Opened {target}."

    def _env(self):
        return {k: v for k, v in os.environ.items() if k not in self.secret_env}

    def _run(self, argv, cwd=None, errors_too=False):
        done = subprocess.run(argv, cwd=cwd or self.root, env=self._env(), capture_output=True,
                              text=True, errors="replace", timeout=60,
                              stdin=subprocess.DEVNULL)
        if done.returncode:
            raise ValueError(f"exit code {done.returncode}: {done.stderr[-1000:].strip()}")
        out = done.stdout + done.stderr if errors_too else done.stdout
        return out[-MAX_OUTPUT:].strip()

    def run_command(self, command):
        # Windows parses the command line itself; splitting it here would keep the quotes.
        argv = command.strip() if os.name == "nt" else shlex.split(command)
        if not argv:
            raise ValueError("empty command")
        return self._run(argv) or "(command finished with no output)"
