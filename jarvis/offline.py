"""Rule-based commands that work with no AI model (English and Roman Urdu)."""
import re

def _wake_pattern(words):
    names = "|".join(re.escape(w.strip()) for w in words if w.strip()) or "jarvis"
    return re.compile(rf"^\s*(?:(?:hey|ok|okay)\s+)?(?:{names})\b[\s,:!.]*", re.I)


_WAKE = _wake_pattern(["jarvis"])


def set_wake_words(words):
    global _WAKE
    _WAKE = _wake_pattern(words)

RULES = [
    (r"(?:briefing|daily briefing|aaj ka plan|good morning)", "briefing", {}),
    (r"add event (?P<when>\d{4}-\d\d-\d\d \d\d?:\d\d) (?P<title>.+)", "event_add", {}),
    (r"(?:events|calendar)", "event_list", {}),
    (r"delete event #?(?P<id>\d+)", "event_delete", {}),
    (r"import calendar (?P<path>.+)", "calendar_import", {}),
    (r"export calendar (?P<path>.+)", "calendar_export", {}),
    (r"key points (?P<path>.+)", "key_points", {}),
    (r"study plan (?P<exam_date>\d{4}-\d\d-\d\d): (?P<topics>.+)", "study_plan", {}),
    (r"(?:progress|my progress)", "progress", {}),
    (r"new project (?P<kind>python|web) (?P<name>\S+)", "project_new", {}),
    (r"projects", "project_list", {}),
    (r"test project (?P<name>\S+)", "project_test", {}),
    (r"git (?P<action>commit) (?P<name>[^\s:]+): (?P<message>.+)", "git", {}),
    (r"git (?P<action>init|status|diff|log) (?P<name>\S+)", "git", {"message": ""}),
    (r"close app (?P<name>.+)", "app_close", {}),
    (r"create workflow (?P<name>[^:]+): (?P<steps>.+)", "workflow_save", {}),
    (r"workflows", "workflow_list", {}),
    (r"delete workflow (?P<name>.+)", "workflow_delete", {}),
    (r"insights", "insights", {}),
    (r"(?:time|what time is it|time kya (?:hua )?hai|date|aaj ki date)", "current_time", {}),
    (r"(?:system info|device info|battery|storage|ram)", "device_info", {}),
    (r"(?:capabilities|what can you do|tum kya kar sakte ho)", "capabilities", {}),
    (r"(?:remember|yaad rakh(?:o|na))(?: that| ke| keh)? (?P<text>.+)", "memory_add", {}),
    (r"(?:what do you remember|memories|(?:tumhe )?kya yaad hai)", "memory_search", {"query": ""}),
    (r"search memory (?P<query>.+)", "memory_search", {}),
    (r"(?:forget|delete memory|bhool jao) #?(?P<id>\d+)", "memory_delete", {}),
    (r"(?:add task|task add karo) (?P<title>.+)", "task_add", {}),
    (r"(?:tasks|my tasks|list tasks|mere tasks(?: dikhao)?)", "task_list", {}),
    (r"(?:done|complete task|task done) #?(?P<id>\d+)", "task_done", {}),
    (r"remind me in (?P<minutes>\d+) min(?:ute)?s? to (?P<title>.+)", "reminder_add", {}),
    (r"(?P<minutes>\d+) min(?:ute)?s? (?:baad|bad) (?:mujhe )?(?P<title>.+?) "
     r"yaad (?:dilana|dilao|karwana)", "reminder_add", {}),
    (r"(?:list files|files dikhao)(?: (?P<path>.+))?", "file_list", {}),
    (r"read file (?P<path>.+)", "file_read", {}),
    (r"write file (?P<path>[^:]+): (?P<content>[\s\S]+)", "file_write", {}),
    (r"delete file (?P<path>.+)", "file_delete", {}),
    (r"read image (?P<path>.+)", "ocr_image", {}),
    (r"(?:open|kholo) (?P<target>.+)", "open_target", {}),
    (r"run (?P<command>.+)", "run_command", {}),
]
_COMPILED = [(re.compile(p, re.I), tool, extra) for p, tool, extra in RULES]

HELP = """Offline commands:
time | system info | capabilities | briefing
remember <fact> | memories | search memory <text> | forget <number>
add task <title> | tasks | done <number> | progress
remind me in <n> minutes to <thing>
add event 2026-12-20 14:00 <title> | events | delete event <number>
import calendar <file.ics> | export calendar <file.ics>
list files | read file <path> | write file <path>: <text> | delete file <path>
key points <pdf, docx or text file> | study plan 2026-12-20: topic, topic
read image <path> | open <app or file> | close app <name> | run <command>
new project python|web <name> | projects | test project <name>
git init|status|diff|log <project> | git commit <project>: <message>
create workflow <name>: <command>; <command> | workflows | delete workflow <name> | insights
With an AI model: summarize <file> | notes <file> | quiz <file> | slides <file> | explain <topic>"""


def strip_wake(text: str) -> str:
    return _WAKE.sub("", text, count=1).strip()


def parse(text: str):
    """Return (tool_name, args) for a recognised command, else None."""
    text = strip_wake(text)
    for pattern, tool, extra in _COMPILED:
        match = pattern.fullmatch(text if tool == "file_write" else text.rstrip(" ?.!"))
        if match:
            args = {k: (v or ".").strip() if k == "path" else v
                    for k, v in match.groupdict().items()}
            return tool, {**args, **extra}
    return None
