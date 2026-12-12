"""Encrypted export and import, for moving data between your own devices."""
import json
from pathlib import Path

from .crypto import Cipher, CryptoError, new_salt


def export_backup(store, path: Path, passphrase: str):
    data = {"memories": [m["text"] for m in store.memories()],
            "tasks": [[t["title"], t["due"], t["done"]] for t in store.tasks(include_done=True)],
            "events": [[e["title"], e["start"]] for e in store.events()],
            "workflows": [[w["name"], w["steps"]] for w in store.workflows()]}
    salt = new_salt()
    token = Cipher(passphrase, salt).encrypt(json.dumps(data))
    path.write_text(json.dumps({"salt": salt.hex(), "data": token}), encoding="utf-8")


def import_backup(store, path: Path, passphrase: str) -> int:
    """Merge a backup: adds what is missing, never deletes or overwrites."""
    try:
        outer = json.loads(path.read_text(encoding="utf-8"))
        cipher = Cipher(passphrase, bytes.fromhex(outer["salt"]))
        data = json.loads(cipher.decrypt(outer["data"]))
    except (ValueError, KeyError, TypeError) as exc:
        raise CryptoError(f"not a JARVIS backup: {exc}")
    added = 0
    have = {m["text"] for m in store.memories()}
    for text in data["memories"]:
        if text not in have:
            store.add_memory(text)
            added += 1
    have = {(t["title"], t["due"]) for t in store.tasks(include_done=True)}
    for title, due, done in data["tasks"]:
        if (title, due) not in have:
            tid = store.add_task(title, due)
            if done:
                store.finish_task(tid)
            added += 1
    have = {(e["title"], e["start"]) for e in store.events()}
    for title, start in data["events"]:
        if (title, start) not in have:
            store.add_event(title, start)
            added += 1
    have = {w["name"] for w in store.workflows()}
    for name, steps in data["workflows"]:
        if name not in have:
            store.save_workflow(name, steps)
            added += 1
    return added
