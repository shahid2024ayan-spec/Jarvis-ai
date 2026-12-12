"""Documents, key points, study plans, progress."""
import re
from collections import Counter
from datetime import date, datetime, timedelta

from ..tools import Tool

LIMIT = 30000
STOP = set("the a an and or of to in is are was were be it this that for on with as by at from "
           "its has have can will which their they we you not but".split())


def extract(path) -> str:
    if path.suffix.lower() == ".pdf":
        try:
            from pypdf import PdfReader
            from pypdf.errors import PyPdfError
        except ImportError:
            raise ValueError("reading PDFs needs the 'pypdf' package")
        try:
            text = ""
            for page in PdfReader(path).pages:
                text += (page.extract_text() or "") + "\n"
                if len(text) > LIMIT:
                    break
        except PyPdfError as exc:
            raise ValueError(f"cannot read this PDF: {exc}")
    elif path.suffix.lower() == ".docx":
        import zipfile
        from xml.etree import ElementTree
        try:
            with zipfile.ZipFile(path) as z:
                if z.getinfo("word/document.xml").file_size > 20_000_000:
                    raise ValueError("document is too large")
                root = ElementTree.fromstring(z.read("word/document.xml"))
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ValueError(f"cannot read this document: {exc}")
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        text = "\n".join("".join(t.text or "" for t in p.iter(ns + "t")) for p in root.iter(ns + "p"))
    else:
        with path.open(encoding="utf-8", errors="replace") as handle:
            text = handle.read(LIMIT + 1)
    if not text.strip():
        raise ValueError("no text found (a scanned page needs 'read image')")
    return text[:LIMIT] + ("\n[truncated]" if len(text) > LIMIT else "")


def key_sentences(text, count=5):
    """Pick the sentences with the most frequent words. Not an AI summary."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", " ".join(text.split())) if len(s) > 30]
    words = [w for w in re.findall(r"[a-z']{3,}", text.lower()) if w not in STOP]
    freq = Counter(words)

    def score(s):
        ws = [w for w in re.findall(r"[a-z']{3,}", s.lower()) if w not in STOP]
        return sum(freq[w] for w in ws) / (len(ws) + 5)

    best = sorted(range(len(sentences)), key=lambda i: -score(sentences[i]))[:count]
    return [sentences[i] for i in sorted(best)]


def register(box):
    store = box.store

    def doc_read(path):
        return extract(box._path(path))

    def key_points(path):
        points = key_sentences(extract(box._path(path)))
        return ("Key sentences (picked by word frequency, not AI):\n- " + "\n- ".join(points)
                if points else "The text is too short to pick key sentences.")

    def study_plan(exam_date, topics):
        exam = datetime.strptime(exam_date.strip(), "%Y-%m-%d").date()
        days = (exam - date.today()).days
        items = [t.strip() for t in topics.split(",") if t.strip()]
        if days < 1 or days > 730 or not items or len(items) > 100:
            raise ValueError("need a future exam date and 1-100 topics separated by commas")
        lines = []
        for i, topic in enumerate(items):
            day = date.today() + timedelta(days=i * days // len(items))
            due = datetime.combine(day, datetime.min.time().replace(hour=18))
            due = max(due, datetime.now() + timedelta(hours=1))
            store.add_task(f"Study: {topic}", due.timestamp())
            lines.append(f"{due:%a %d %b}: {topic}")
        store.add_event(f"Exam ({', '.join(items)[:40]})",
                        datetime.combine(exam, datetime.min.time().replace(hour=9)).timestamp())
        return "Study plan created:\n" + "\n".join(lines) + "\nExam added to the calendar at 09:00."

    def progress():
        rows = store.tasks(include_done=True)

        def line(label, items):
            done = sum(t["done"] for t in items)
            return f"{label}: {done}/{len(items)} done" + (f" ({100 * done // len(items)}%)" if items else "")

        return "\n".join([line("All tasks", rows),
                          line("Study topics", [t for t in rows if t["title"].startswith("Study: ")])])

    for tool in [
        Tool("doc_read", "Read text from a PDF, DOCX or text file", {"path": "workspace file"},
             doc_read, private=True),
        Tool("key_points", "Pick key sentences from a document without AI",
             {"path": "workspace file"}, key_points, private=True),
        Tool("study_plan", "Spread topics over the days before an exam",
             {"exam_date": "YYYY-MM-DD", "topics": "comma separated"}, study_plan, private=True),
        Tool("progress", "Task and study progress", {}, progress, private=True),
    ]:
        box.add(tool)
