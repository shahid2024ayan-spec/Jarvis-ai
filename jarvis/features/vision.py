"""Screen captures (taken by the browser after the user picks a screen) and OCR."""
import base64
import binascii
import re
import subprocess
import time

ERROR = re.compile(r"error|exception|traceback|failed|failure|denied|not found|fatal", re.I)


def analyse_capture(box, data_url: str) -> str:
    match = re.fullmatch(r"data:image/png;base64,([A-Za-z0-9+/=]+)", data_url)
    if not match:
        raise ValueError("expected a PNG image")
    try:
        raw = base64.b64decode(match.group(1), validate=True)
    except binascii.Error:
        raise ValueError("damaged image")
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("expected a PNG image")
    name = f"captures/screen-{time.time_ns()}.png"
    target = box._path(name)
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(raw)
    try:
        result = box.ocr_image(name)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        box.store.log("screen_capture", name, "failed")
        return f"Saved {name}, but could not read it: {exc}"
    box.store.log("screen_capture", name, "ok")
    errors = [line for line in result.splitlines() if ERROR.search(line)]
    found = "\n\nPossible errors on screen:\n" + "\n".join(errors[:10]) if errors else ""
    return f"Saved {name}. Text on screen:\n{result[:3000]}{found}"
