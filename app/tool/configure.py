"""Add permissions to the platform folders that `flutter create` generates."""
import plistlib
from pathlib import Path

root = Path(__file__).resolve().parent.parent

manifest = root / "android/app/src/main/AndroidManifest.xml"
if manifest.exists():
    text = manifest.read_text()
    extra = """
    <uses-permission android:name="android.permission.INTERNET"/>
    <uses-permission android:name="android.permission.RECORD_AUDIO"/>
    <queries>
        <intent><action android:name="android.speech.RecognitionService"/></intent>
        <intent><action android:name="android.intent.action.TTS_SERVICE"/></intent>
    </queries>"""
    if "RECORD_AUDIO" not in text:
        head = text.index(">", text.index("<manifest")) + 1
        text = text[:head] + extra + text[head:]
    text = text.replace('android:label="jarvis"', 'android:label="JARVIS" android:allowBackup="false"')
    manifest.write_text(text)

for name in ("DebugProfile", "Release"):
    path = root / f"macos/Runner/{name}.entitlements"
    if path.exists():
        data = plistlib.loads(path.read_bytes())
        data["com.apple.security.network.client"] = True
        data["com.apple.security.device.audio-input"] = True
        path.write_bytes(plistlib.dumps(data))

info = root / "macos/Runner/Info.plist"
if info.exists():
    data = plistlib.loads(info.read_bytes())
    data["NSMicrophoneUsageDescription"] = "JARVIS listens only when you press the microphone."
    data["NSSpeechRecognitionUsageDescription"] = "Used to turn your speech into text."
    info.write_bytes(plistlib.dumps(data))
