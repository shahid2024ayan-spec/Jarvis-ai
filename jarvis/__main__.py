"""Run: python -m jarvis  (web UI)  or  python -m jarvis --cli"""
import argparse
import getpass
import os
import secrets
import sys
import webbrowser
from pathlib import Path

from . import config as cfg
from .app import App
from .autostart import set_autostart
from .backup import export_backup, import_backup
from .crypto import CryptoError
from .server import make_server


def cli(app):
    conv = app.store.new_conversation()
    print("JARVIS terminal mode. Type 'help', or 'exit' to quit.")
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            return print()
        if text.lower() in ("exit", "quit"):
            return
        for item in app.store.pop_due():
            print(f"REMINDER: {item['title']}")
        if not text:
            continue
        result = app.brain.handle(conv, text)
        while "approval" in result:
            a = result["approval"]
            if a["sends_to"]:
                print(f"The result will be sent to {a['sends_to']}.")
            answer = input(f"Allow {a['tool']} {a['args']}? [y/N] ").strip().lower()
            result = app.brain.approve(a["token"], answer == "y")
        print(f"jarvis> {result['reply']}")


def token_for(home: Path) -> str:
    """A stable link token, readable only by this user."""
    path = home / "token"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_urlsafe(24))
    return path.read_text().strip()


def main():
    parser = argparse.ArgumentParser(prog="jarvis")
    parser.add_argument("--cli", action="store_true", help="terminal mode")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--url", action="store_true", help="print the link and exit")
    parser.add_argument("--encrypt", action="store_true", help="turn on database encryption")
    parser.add_argument("--backup", metavar="FILE", help="write an encrypted backup")
    parser.add_argument("--restore", metavar="FILE", help="merge an encrypted backup")
    parser.add_argument("--autostart", choices=["on", "off"], help="start at login")
    args = parser.parse_args()
    try:
        if args.autostart:
            return print(set_autostart(args.autostart == "on"))
        home = cfg.data_dir()
        url = f"http://127.0.0.1:{args.port}/#{token_for(home)}"
        if args.url:
            return print(url)
        app = open_app(home, args.encrypt)
        try:
            if args.backup or args.restore:
                secret = getpass.getpass("Backup passphrase: ")
                if args.backup:
                    export_backup(app.store, Path(args.backup), secret)
                    return print("Backup written.")
                return print(f"Added {import_backup(app.store, Path(args.restore), secret)} item(s).")
            for problem in app.problems:
                print(problem, file=sys.stderr)
            if args.cli:
                return cli(app)
            server = make_server(app, token_for(home), args.port)
            url = f"http://127.0.0.1:{server.server_address[1]}/#{token_for(home)}"
            if sys.stdout:  # pythonw on Windows has no console
                print(f"JARVIS is running. Open: {url}\nPress Ctrl+C to stop.", flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.server_close()
        finally:
            app.close()
    except (CryptoError, ValueError, OSError) as exc:
        raise SystemExit(f"Error: {exc}")


def open_app(home: Path, encrypt: bool) -> App:
    passphrase = os.environ.get("JARVIS_PASSPHRASE", "")
    if encrypt and not passphrase:
        passphrase = getpass.getpass("New passphrase (8+ characters; it cannot be recovered): ")
        if passphrase != getpass.getpass("Repeat it: "):
            raise ValueError("passphrases do not match")
        if not passphrase:
            raise ValueError("empty passphrase")
    try:
        return App(home, passphrase)
    except CryptoError:
        if passphrase:
            raise
        return App(home, getpass.getpass("Passphrase: "))


if __name__ == "__main__":
    main()
