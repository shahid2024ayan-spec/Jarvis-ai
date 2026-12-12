"""Wires the modules together."""
from pathlib import Path
from typing import Optional

from . import config as cfg
from . import mcp, offline
from .brain import Brain
from .providers import Provider, Router
from .store import Store
from .tools import Toolbox


class App:
    def __init__(self, home: Optional[Path] = None, passphrase: str = ""):
        self.home = home or cfg.data_dir()
        self.config = cfg.load(self.home)
        offline.set_wake_words(self.config["wake_words"])
        self.store = Store(self.home / "jarvis.db", passphrase)
        enabled = [p for p in self.config["providers"] if p.get("enabled")]
        secret_env = [p["api_key_env"] for p in self.config["providers"] if p.get("api_key_env")]
        tools = Toolbox(self.store, self.config["workspace"], secret_env + ["JARVIS_PASSPHRASE"])
        self.mcp, self.problems = mcp.connect(tools, self.config["mcp_servers"])
        self.brain = Brain(self.store, tools, Router([Provider(p) for p in enabled]), self.config)

    def close(self):
        for client in self.mcp:
            client.close()
        self.store.close()
