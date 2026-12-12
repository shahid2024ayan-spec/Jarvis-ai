"""Project scaffolds, git, tests, and closing apps."""
import os
import re
import sys

from ..tools import Tool

TEMPLATES = {
    "python": {
        "main.py": 'def greet(name: str) -> str:\n    return f"Hello, {name}!"\n\n\n'
                   'if __name__ == "__main__":\n    print(greet("world"))\n',
        "test_main.py": 'import unittest\n\nfrom main import greet\n\n\nclass MainTest(unittest.TestCase):\n'
                        '    def test_greet(self):\n        self.assertEqual(greet("A"), "Hello, A!")\n',
        "README.md": "# __NAME__\n\nRun: `python main.py`\nTest: `python -m unittest`\n",
        ".gitignore": "__pycache__/\n",
    },
    "web": {
        "index.html": '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
                      '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
                      '<title>__NAME__</title>\n<link rel="stylesheet" href="style.css">\n</head>\n<body>\n'
                      '<h1>__NAME__</h1>\n<button id="go">Click me</button>\n<p id="out"></p>\n'
                      '<script src="app.js"></script>\n</body>\n</html>\n',
        "style.css": "body { font-family: system-ui, sans-serif; margin: 2rem; }\n",
        "app.js": 'document.getElementById("go").onclick = () => {\n'
                  '  document.getElementById("out").textContent = "It works";\n};\n',
        "README.md": "# __NAME__\n\nOpen index.html in a browser.\n",
    },
}


def register(box):
    def project_new(kind, name):
        kind = kind.lower()
        if kind not in TEMPLATES or not re.fullmatch(r"[\w-]{1,50}", name):
            raise ValueError("use: new project python|web NAME (letters, digits, - and _)")
        folder = box._path(name)
        if folder.exists():
            raise ValueError(f"{name} already exists")
        folder.mkdir()
        for file, content in TEMPLATES[kind].items():
            (folder / file).write_text(content.replace("__NAME__", name), encoding="utf-8")
        return f"Created {kind} project '{name}': {', '.join(sorted(TEMPLATES[kind]))}"

    def project_list():
        rows = [p.name for p in box.root.iterdir() if p.is_dir() and not p.name.startswith(".")]
        return "\n".join(sorted(rows)) or "No projects yet."

    def project_test(name):
        folder = box._path(name)
        if not folder.is_dir():
            raise ValueError("no such project")
        return box._run([sys.executable, "-m", "unittest", "discover", "-v"], cwd=folder, errors_too=True)

    def git(action, name, message):
        folder = box._path(name)
        if not folder.is_dir():
            raise ValueError("no such project")
        if action != "init" and not (folder / ".git").exists():
            raise ValueError("not a git repository; run 'git init NAME' first")
        commands = {"init": [["init"]], "status": [["status", "--short", "--branch"]],
                    "diff": [["diff", "--no-ext-diff"]], "log": [["log", "--oneline", "-15"]],
                    "commit": [["add", "-A"], ["commit", "-m", message]]}
        if action not in commands or (action == "commit" and not message.strip()):
            raise ValueError("actions: init, status, diff, log, commit (with a message)")
        out = [box._run(["git", *args], cwd=folder) for args in commands[action]]
        return "\n".join(x for x in out if x) or "(no output)"

    def app_close(name):
        try:
            import psutil
        except ImportError:
            raise ValueError("closing apps needs the 'psutil' package")
        wanted = {name.lower(), name.lower() + ".exe"}
        count = 0
        for proc in psutil.process_iter(["name"]):
            if (proc.info["name"] or "").lower() in wanted and proc.pid != os.getpid():
                try:
                    proc.terminate()
                    count += 1
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
        return f"Asked {count} process(es) named {name} to close." if count else f"No closable process named {name}."

    for tool in [
        Tool("project_new", "Create a starter project", {"kind": "python or web", "name": "folder"},
             project_new, sensitive=True),
        Tool("project_list", "List project folders", {}, project_list, private=True),
        Tool("project_test", "Run a Python project's tests", {"name": "folder"}, project_test,
             sensitive=True, private=True),
        Tool("git", "Git in a project", {"action": "init|status|diff|log|commit", "name": "folder",
             "message": "commit message or empty"}, git, sensitive=True, private=True),
        Tool("app_close", "Close a running app by process name", {"name": "process name"},
             app_close, sensitive=True),
    ]:
        box.add(tool)
