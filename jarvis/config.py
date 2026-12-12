"""Configuration. API keys are never stored here, only env-var names."""
import json
import os
from pathlib import Path

DEFAULTS = {
    "assistant_name": "Jarvis",
    "personality": "Helpful, concise and honest. Reply in the user's language (English or Roman Urdu).",
    "workspace": "~/JarvisWorkspace",
    "share_memory_with_cloud": False,
    "wake_words": ["jarvis"],
    "mcp_servers": [],
    "providers": [
        {"name": "ollama", "enabled": True, "local": True,
         "base_url": "http://127.0.0.1:11434/v1", "model": "llama3.2", "tags": []},
        {"name": "groq", "enabled": False, "local": False,
         "base_url": "https://api.groq.com/openai/v1", "model": "SET_MODEL_NAME",
         "api_key_env": "GROQ_API_KEY", "tags": []},
        {"name": "openrouter", "enabled": False, "local": False,
         "base_url": "https://openrouter.ai/api/v1", "model": "SET_MODEL_NAME",
         "api_key_env": "OPENROUTER_API_KEY", "tags": ["code"]},
    ],
}


def data_dir() -> Path:
    path = Path(os.environ.get("JARVIS_HOME", "~/.jarvis")).expanduser()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def load(home: Path) -> dict:
    """Load config.json, creating it with defaults on first run."""
    path = home / "config.json"
    if not path.exists():
        path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
    try:
        user = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot read {path}: {exc}")
    return {**DEFAULTS, **user}
