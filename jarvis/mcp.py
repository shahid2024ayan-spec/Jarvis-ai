"""Minimal MCP client over stdio. Every MCP tool call needs approval."""
import json
import queue
import re
import subprocess
import threading

from .tools import Tool


class MCPError(OSError):
    pass


class MCPClient:
    def __init__(self, command: list, env: dict, timeout: float = 30):
        self.timeout = timeout
        self._id = 0
        self._lock = threading.Lock()
        self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, env=env, text=True,
                                     encoding="utf-8")
        self._lines: queue.Queue = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "jarvis", "version": "0.2"}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _read(self):
        for line in self.proc.stdout:
            self._lines.put(line)
        self._lines.put(None)

    def _send(self, message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params):
        with self._lock:
            self._id += 1
            self._send({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params})
            while True:
                try:
                    line = self._lines.get(timeout=self.timeout)
                except queue.Empty:
                    raise MCPError("MCP server timed out")
                if line is None:
                    raise MCPError("MCP server stopped")
                try:
                    reply = json.loads(line)
                except ValueError:
                    continue
                if reply.get("id") == self._id and "method" not in reply:
                    if "error" in reply:
                        raise MCPError(str(reply["error"].get("message")))
                    return reply.get("result", {})

    def close(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        for stream in (self.proc.stdin, self.proc.stdout):
            stream.close()


def connect(box, servers: list) -> tuple:
    """Start configured servers and register their tools. Returns (clients, problems)."""
    clients: list = []
    problems: list = []
    for server in servers:
        try:
            client = MCPClient(server["command"], box._env())
            clients.append(client)
            for item in client.request("tools/list", {}).get("tools", []):
                box.add(_tool(client, server["name"], item))
        except (OSError, KeyError, TypeError, ValueError) as exc:
            problems.append(f"MCP server {server.get('name', '?')}: {exc}")
    return clients, problems


def _tool(client, server, item):
    def call(**args):
        result = client.request("tools/call", {"name": item["name"], "arguments": args})
        text = "\n".join(c.get("text", "") for c in result.get("content", [])
                         if c.get("type") == "text")
        if result.get("isError"):
            raise ValueError(text or "the MCP tool reported an error")
        return text[:8000] or "(no text result)"

    name = re.sub(r"\W", "_", f"mcp_{server}_{item['name']}")[:64]
    return Tool(name, item.get("description", "")[:500], {}, call, sensitive=True, private=True,
                raw_schema=item.get("inputSchema") or {"type": "object", "properties": {}})
