"""SQLite storage: memories, conversations, tasks, reminders, audit log."""
import os
import sqlite3
import threading
import time
from pathlib import Path

from .crypto import Cipher, CryptoError, new_salt

SCHEMA = """
CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, text TEXT NOT NULL, created REAL);
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, title TEXT, created REAL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conv INTEGER, role TEXT,
  content TEXT, private INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL,
  done INTEGER DEFAULT 0, due REAL, notified INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, action TEXT, detail TEXT,
  outcome TEXT, created REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, title TEXT NOT NULL,
  start REAL NOT NULL, notified INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS workflows(name TEXT PRIMARY KEY, steps TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
"""

# Columns holding personal text.
SECRET = {"memories": "text", "conversations": "title", "messages": "content",
          "tasks": "title", "events": "title", "workflows": "steps", "audit": "detail"}


class Store:
    def __init__(self, path: Path, passphrase: str = ""):
        self._lock = threading.RLock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(SCHEMA)
        if os.name == "posix":
            os.chmod(path, 0o600)
        self._cipher = None
        try:
            self._unlock(passphrase)
        except CryptoError:
            self._db.close()
            raise

    @property
    def encrypted(self):
        return self._cipher is not None

    def _unlock(self, passphrase):
        meta = {r["key"]: r["value"] for r in self._db.execute("SELECT * FROM meta")}
        if "salt" in meta:
            if not passphrase:
                raise CryptoError("this database is encrypted; a passphrase is required")
            cipher = Cipher(passphrase, bytes.fromhex(meta["salt"]))
            cipher.decrypt(meta["check"])
            self._cipher = cipher
        elif passphrase:
            salt = new_salt()
            cipher = Cipher(passphrase, salt)
            self._db.execute("PRAGMA secure_delete=ON")
            with self._db:  # one transaction: all encrypted, or nothing changes
                for table, column in SECRET.items():
                    for row in self._db.execute(f"SELECT rowid AS k, {column} AS v FROM {table}").fetchall():
                        self._db.execute(f"UPDATE {table} SET {column}=? WHERE rowid=?",
                                         (cipher.encrypt(row["v"] or ""), row["k"]))
                self._db.executemany("INSERT INTO meta VALUES(?,?)",
                                     [("salt", salt.hex()), ("check", cipher.encrypt("ok"))])
            self._db.execute("VACUUM")  # drop leftover plaintext pages
            self._cipher = cipher

    def _enc(self, text):
        return self._cipher.encrypt(text) if self._cipher else text

    def _dec(self, row):
        if self._cipher:
            for key in ("text", "title", "content", "steps", "detail"):
                if row.get(key) is not None:
                    row[key] = self._cipher.decrypt(row[key])
        return row

    def close(self):
        self._db.close()

    def _run(self, sql, args=()):
        with self._lock, self._db:
            cur = self._db.execute(sql, args)
            return [self._dec(dict(r)) for r in cur.fetchall()], cur.lastrowid, cur.rowcount

    # memories
    def add_memory(self, text):
        return self._run("INSERT INTO memories(text,created) VALUES(?,?)",
                         (self._enc(text), time.time()))[1]

    def memories(self, query=""):
        rows = self._run("SELECT * FROM memories ORDER BY id DESC")[0]
        return [r for r in rows if query.casefold() in r["text"].casefold()]

    def edit_memory(self, mid, text):
        return self._run("UPDATE memories SET text=? WHERE id=?", (self._enc(text), mid))[2] > 0

    def delete_memory(self, mid):
        return self._run("DELETE FROM memories WHERE id=?", (mid,))[2] > 0

    # conversations
    def new_conversation(self, title="New chat"):
        return self._run("INSERT INTO conversations(title,created) VALUES(?,?)",
                         (self._enc(title), time.time()))[1]

    def conversations(self, query=""):
        q = query.casefold()
        rows = self._run("SELECT * FROM conversations ORDER BY id DESC")[0]
        if not q:
            return rows
        hits = {m["conv"] for m in self._run("SELECT * FROM messages")[0]
                if q in m["content"].casefold()}
        return [r for r in rows if r["id"] in hits or q in r["title"].casefold()]

    def add_message(self, conv, role, content, private=False):
        self._run("INSERT INTO messages(conv,role,content,private,created) VALUES(?,?,?,?,?)",
                  (conv, role, self._enc(content), int(private), time.time()))
        if role == "user":
            rows = self._run("SELECT * FROM conversations WHERE id=?", (conv,))[0]
            if rows and rows[0]["title"] == "New chat":
                self._run("UPDATE conversations SET title=? WHERE id=?",
                          (self._enc(content[:40]), conv))

    def messages(self, conv, limit=200):
        rows = self._run("SELECT * FROM messages WHERE conv=? ORDER BY id DESC LIMIT ?",
                         (conv, limit))[0]
        return rows[::-1]

    # tasks and reminders
    def add_task(self, title, due=None):
        return self._run("INSERT INTO tasks(title,due,created) VALUES(?,?,?)",
                         (self._enc(title), due, time.time()))[1]

    def tasks(self, include_done=False):
        where = "" if include_done else "WHERE done=0"
        return self._run(f"SELECT * FROM tasks {where} ORDER BY due IS NULL, due, id")[0]

    def finish_task(self, tid):
        return self._run("UPDATE tasks SET done=1 WHERE id=? AND done=0", (tid,))[2] > 0

    # calendar
    def add_event(self, title, start):
        return self._run("INSERT INTO events(title,start) VALUES(?,?)",
                         (self._enc(title), start))[1]

    def events(self, since=0.0, until=1e12):
        return self._run("SELECT * FROM events WHERE start>=? AND start<? ORDER BY start",
                         (since, until))[0]

    def delete_event(self, eid):
        return self._run("DELETE FROM events WHERE id=?", (eid,))[2] > 0

    def pop_due(self, now=None):
        """Due reminders and events starting within 30 minutes, each exactly once."""
        now = now or time.time()
        with self._lock:
            tasks = self._run("SELECT * FROM tasks WHERE done=0 AND notified=0 AND due<=?", (now,))[0]
            events = self._run("SELECT * FROM events WHERE notified=0 AND start<=? AND start>?",
                               (now + 1800, now - 3600))[0]
            for table, rows in (("tasks", tasks), ("events", events)):
                for row in rows:
                    self._run(f"UPDATE {table} SET notified=1 WHERE id=?", (row["id"],))
        return tasks + [{**e, "title": time.strftime("Event at %H:%M: ", time.localtime(e["start"]))
                         + e["title"]} for e in events]

    # workflows
    def save_workflow(self, name, steps_json):
        self._run("INSERT OR REPLACE INTO workflows VALUES(?,?)", (name, self._enc(steps_json)))

    def workflows(self):
        return self._run("SELECT * FROM workflows ORDER BY name")[0]

    def delete_workflow(self, name):
        return self._run("DELETE FROM workflows WHERE name=?", (name,))[2] > 0

    # audit
    def log(self, action, detail, outcome):
        self._run("INSERT INTO audit(action,detail,outcome,created) VALUES(?,?,?,?)",
                  (action, self._enc(detail[:500]), outcome, time.time()))

    def audit(self, limit=50):
        return self._run("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))[0]
