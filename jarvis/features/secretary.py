"""Calendar, ICS import/export, daily briefing."""
import re
import time
from datetime import datetime, timedelta, timezone

from ..tools import Tool


def _stamp(when: str) -> float:
    return datetime.strptime(when.strip(), "%Y-%m-%d %H:%M").timestamp()


def _fmt(ts):
    return time.strftime("%a %d %b %H:%M", time.localtime(ts))


def parse_ics(text):
    """Read single events. Recurrence rules and named time zones are not handled."""
    text = re.sub(r"\r?\n[ \t]", "", text)
    events, skipped = [], 0
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        title = re.search(r"^SUMMARY[^:\n]*:(.*?)\r?$", block, re.M)
        start = re.search(r"^DTSTART([^:\n]*):(\d{8})(?:T(\d{6})(Z)?)?", block, re.M)
        if not start or "RRULE" in block or "TZID" in start.group(1):
            skipped += 1
            continue
        _, day, clock, utc = start.groups()
        moment = datetime.strptime(day + (clock or "000000"), "%Y%m%d%H%M%S")
        if utc:
            moment = moment.replace(tzinfo=timezone.utc)
        name = title.group(1) if title else "Untitled"
        name = re.sub(r"\\([,;\\])", r"\1", name).replace("\\n", " ")
        events.append((name, moment.timestamp()))
    return events, skipped


def register(box):
    store = box.store

    def event_add(when, title):
        if not title.strip():
            raise ValueError("event needs a title")
        return f"Added event #{store.add_event(title.strip(), _stamp(when))}."

    def event_list():
        rows = store.events(time.time() - 3600)
        return "\n".join(f"#{e['id']} {_fmt(e['start'])} {e['title']}" for e in rows) or "No upcoming events."

    def event_delete(id):
        return f"Deleted event #{id}." if store.delete_event(int(id)) else f"No event #{id}."

    def calendar_import(path):
        found, skipped = parse_ics(box._path(path).read_text(encoding="utf-8", errors="replace"))
        have = {(e["title"], e["start"]) for e in store.events()}
        new = [e for e in found if e not in have]
        for title, start in new:
            store.add_event(title, start)
        return f"Imported {len(new)} event(s); skipped {skipped} recurring or time-zone events."

    def calendar_export(path):
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//JARVIS//EN"]
        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        for e in store.events():
            start = datetime.fromtimestamp(e["start"], timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            title = re.sub(r"([,;\\])", r"\\\1", e["title"]).replace("\n", " ")
            lines += ["BEGIN:VEVENT", f"UID:{e['id']}@jarvis", f"DTSTAMP:{now}",
                      f"DTSTART:{start}", f"SUMMARY:{title}", "END:VEVENT"]
        box.file_write(path, "\n".join(lines + ["END:VCALENDAR", ""]))
        return f"Exported calendar to {path}."

    def briefing():
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = (today + timedelta(days=1)).timestamp()
        week = (today + timedelta(days=8)).timestamp()
        now = time.time()
        tasks = store.tasks()
        out = [f"Briefing for {today:%A, %d %B}"]

        def section(title, rows):
            out.append(f"\n{title}:")
            out.extend(rows or ["  nothing"])

        section("Today's events", [f"  {_fmt(e['start'])} {e['title']}"
                                   for e in store.events(today.timestamp(), tomorrow)])
        section("Next 7 days", [f"  {_fmt(e['start'])} {e['title']}"
                                for e in store.events(tomorrow, week)])
        section("Overdue", [f"  #{t['id']} {t['title']}" for t in tasks if t["due"] and t["due"] < now])
        section("Due today", [f"  #{t['id']} {t['title']}" for t in tasks
                              if t["due"] and now <= t["due"] < tomorrow])
        out.append(f"\nOpen tasks in total: {len(tasks)}")
        return "\n".join(out)

    for tool in [
        Tool("event_add", "Add a calendar event", {"when": "YYYY-MM-DD HH:MM", "title": "name"},
             event_add, private=True),
        Tool("event_list", "Upcoming events", {}, event_list, private=True),
        Tool("event_delete", "Delete an event", {"id": "event number"}, event_delete,
             sensitive=True, private=True),
        Tool("calendar_import", "Import an .ics file", {"path": "workspace file"},
             calendar_import, sensitive=True, private=True),
        Tool("calendar_export", "Export events to .ics", {"path": "workspace file"},
             calendar_export, sensitive=True, private=True),
        Tool("briefing", "Daily briefing", {}, briefing, private=True),
    ]:
        box.add(tool)
