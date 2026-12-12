"""One adapter for any OpenAI-compatible chat API, plus routing and fallback."""
import json
import os
import re
import urllib.error
import urllib.request


class ProviderError(Exception):
    pass


class Provider:
    def __init__(self, cfg: dict, timeout: float = 60):
        self.name = cfg["name"]
        self.base_url = cfg["base_url"].rstrip("/")
        self.model = cfg["model"]
        self.local = bool(cfg.get("local", False))
        self.tags = cfg.get("tags", [])
        self.key_env = cfg.get("api_key_env", "")
        self.timeout = timeout
        if self.local and not re.match(r"https?://(127\.0\.0\.1|localhost|\[::1\])[:/]",
                                       self.base_url + "/"):
            self.local = False  # never trust a "local" flag on a remote address

    def chat(self, messages: list, tools: list) -> dict:
        headers = {"Content-Type": "application/json", "User-Agent": "jarvis/0.1"}
        if self.key_env:
            key = os.environ.get(self.key_env)
            if not key:
                raise ProviderError(f"environment variable {self.key_env} is not set")
            if not (self.base_url.startswith("https://") or self.local):
                raise ProviderError("refusing to send an API key over plain HTTP")
            headers["Authorization"] = f"Bearer {key}"
        body = {"model": self.model, "messages": messages}
        if tools:
            body["tools"] = tools
        request = urllib.request.Request(f"{self.base_url}/chat/completions",
                                         json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                message = json.load(response)["choices"][0]["message"]
        except urllib.error.HTTPError as exc:
            raise ProviderError(f"HTTP {exc.code}") from exc
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"{type(exc).__name__}: {exc}") from exc
        if not isinstance(message, dict):
            raise ProviderError("malformed response")
        return message


class Router:
    def __init__(self, providers: list):
        self.providers = providers

    def order(self, text: str, local_only=False) -> list:
        """Providers tagged for the task first, then the rest in config order."""
        wanted = "code" if re.search(r"\b(code|bug|error|python|dart|function)\b", text, re.I) else ""
        pool = [p for p in self.providers if p.local or not local_only]
        return sorted(pool, key=lambda p: wanted not in p.tags if wanted else False)
