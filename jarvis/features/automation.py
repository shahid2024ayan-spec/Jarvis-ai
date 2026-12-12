"""Saved workflows (also custom commands) and self-review suggestions."""
import json
from collections import Counter

from .. import offline
from ..tools import Tool


def split_steps(steps: str) -> list:
    return [s.strip() for s in steps.split(";") if s.strip()]


def register(box):
    store = box.store

    def workflow_save(name, steps):
        name = " ".join(name.lower().split())
        items = split_steps(steps)
        if not name or offline.parse(name):
            raise ValueError("choose a name that is not already a command")
        if not 0 < len(items) <= 20:
            raise ValueError("a workflow needs 1-20 steps separated by ';'")
        for step in items:
            parsed = offline.parse(step)
            if not parsed or parsed[0].startswith("workflow"):
                raise ValueError(f"not an allowed offline command: {step}")
        store.save_workflow(name, json.dumps(items))
        return f"Saved workflow '{name}' with {len(items)} step(s). Type its name to run it."

    def workflow_list():
        return "\n".join(f"{w['name']}: {'; '.join(json.loads(w['steps']))}"
                         for w in store.workflows()) or "No workflows saved."

    def workflow_delete(name):
        ok = store.delete_workflow(" ".join(name.lower().split()))
        return f"Deleted workflow '{name}'." if ok else f"No workflow '{name}'."

    def insights():
        audit = store.audit(500)
        ran = [a for a in audit if a["outcome"] in ("ok", "failed")]
        failed = Counter(a["action"] for a in audit if a["outcome"] == "failed")
        out = [f"Actions reviewed: {len(ran)}; failed: {sum(failed.values())}"]
        out += [f"Recurring problem: {name} failed {n} times" for name, n in failed.items() if n >= 3]
        typed = Counter()
        for conv in store.conversations():
            typed.update(m["content"].strip().lower() for m in store.messages(conv["id"])
                         if m["role"] == "user" and offline.parse(m["content"]))
        saved = {s.lower() for w in store.workflows() for s in json.loads(w["steps"])}
        for text, n in typed.most_common(5):
            if n >= 3 and text not in saved:
                out.append(f"You typed '{text}' {n} times. You could save it: create workflow NAME: {text}")
        return "\n".join(out)

    for tool in [
        Tool("workflow_save", "Save a named list of offline commands",
             {"name": "trigger phrase", "steps": "commands separated by ;"}, workflow_save,
             sensitive=True, private=True),
        Tool("workflow_list", "List workflows", {}, workflow_list, private=True),
        Tool("workflow_delete", "Delete a workflow", {"name": "name"}, workflow_delete,
             sensitive=True, private=True),
        Tool("insights", "Review failures and repeated commands", {}, insights, private=True),
    ]:
        box.add(tool)
