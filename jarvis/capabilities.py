"""Platform capability registry. States only what this build really does."""
import platform
import shutil

SUPPORTED = "Supported"
PARTIAL = "Partially supported"
PERMISSION = "Permission required"
NATIVE = "Requires additional native integration"
UNSUPPORTED = "Unsupported"


def registry(system: str = "") -> list:
    system = system or platform.system()
    desktop = system in ("Windows", "Linux", "Darwin")
    opener = system in ("Windows", "Darwin") or bool(shutil.which("xdg-open"))
    rows = [
        ("Text chat, history, memory, tasks", SUPPORTED if desktop else UNSUPPORTED, ""),
        ("Files inside the workspace folder", PERMISSION, "Writes and deletes ask first"),
        ("Open apps and files", PERMISSION if desktop and opener else UNSUPPORTED, ""),
        ("Close apps", PERMISSION, "By process name; needs psutil"),
        ("Run development commands", PERMISSION, "Each command asks first; not sandboxed"),
        ("Device information", PARTIAL, "Battery and RAM need the psutil package"),
        ("OCR of an image file", SUPPORTED if shutil.which("tesseract") else UNSUPPORTED,
         "Needs Tesseract installed"),
        ("Screen capture and text reading", PERMISSION, "You pick the screen in the browser; one still image"),
        ("Voice input and output", PARTIAL,
         "Browser speech API; some browsers send audio to an online service"),
        ("Wake word", PARTIAL, "Only while the page is open and listening"),
        ("Start at login", PARTIAL, "Turn on with --autostart on"),
        ("Notifications", PARTIAL, "Only while the page is open"),
        ("Floating assistant", NATIVE, "Not implemented"),
        ("Keyboard, mouse, touch and settings control", NATIVE, "Not implemented"),
        ("Android app", NATIVE, "Not built"),
    ]
    return [{"feature": f, "status": s, "note": n} for f, s, n in rows]
