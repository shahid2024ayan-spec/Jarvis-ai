# JARVIS 0.2

A local-first assistant that runs on your computer and opens in your browser.
It needs Python (tested with 3.13 on Linux only) and no extra packages.
It covers much of the JARVIS specification, not all of it; see STATUS.md for what is missing.

## Start
Unzip, open a terminal in the `jarvis` folder, then:

    python -m jarvis          # browser interface (use python3 on Linux and macOS)
    python -m jarvis --cli    # terminal mode

Type `help` for offline commands. Roman Urdu examples: `yaad rakho ke ...`,
`kya yaad hai`, `mere tasks dikhao`, `10 minute baad chai yaad dilana`.

## Add an AI model
Settings are in `~/.jarvis/config.json` (created on first run). Restart after editing.

- **Free and private:** install Ollama, run `ollama pull llama3.2`. It is enabled by default.
  Use a model that supports tool calling.
- **Cloud:** set `"enabled": true` and a model name for groq, openrouter, or any
  OpenAI-compatible service, and put the key in the environment variable named by
  `api_key_env`. Check each service's current pricing and limits yourself.

Providers are tried in the listed order. Ones tagged `code` go first for coding questions.

## Optional packages
Everything basic works without these: `cryptography` (encryption, backup), `pypdf` (PDF),
`psutil` (RAM, battery, closing apps), Tesseract (reading images and the screen).
Install the Python ones with `pip install cryptography pypdf psutil`.
On Windows, install Tesseract separately and add it to PATH.

## Things to try
- `briefing`, `add event 2027-01-10 09:00 Physics exam`
- `study plan 2027-01-10: motion, optics, waves`, then `progress`
- Put a PDF in `~/JarvisWorkspace`, then `key points book.pdf` (no AI) or `quiz book.pdf` (AI)
- `new project python demo`, `test project demo`, `git init demo`
- `create workflow morning: briefing; tasks`, then just type `morning`
- **Read screen** button: choose a window; JARVIS reads its text and lists error lines

## Commands for the program itself
    python -m jarvis --encrypt          # encrypt the database with a passphrase
    python -m jarvis --backup my.bak    # encrypted export (to move to another computer)
    python -m jarvis --restore my.bak   # merge it in; nothing is deleted
    python -m jarvis --autostart on     # start at login (off to remove)
    python -m jarvis --url              # print the link to a running copy
    python build.py                     # make dist/jarvis.pyz, a single-file release

A forgotten passphrase cannot be recovered. Encryption covers stored text, not workspace
files, captures, workflow names or dates. It does not work with autostart, which cannot ask
for the passphrase. `JARVIS_PASSPHRASE` can supply it, but that exposes it to your account.

## MCP servers
Add to config.json, then restart. Every MCP tool call asks first. Only add servers you trust:
they run as programs with your permissions.

    "mcp_servers": [{"name": "example", "command": ["path-to-server", "--option"]}]

Other settings: `"wake_words": ["jarvis", "friday"]`, `assistant_name`, `personality`.

## Safety and privacy
- File tools only reach `~/JarvisWorkspace`. Deleted and overwritten files are copied to `.trash`.
- Writing, deleting, opening, running and saving memories ask first.
- Saved memories and earlier personal results are not sent to cloud models. What you type
  in a chat is. Approving a tool for a cloud model sends its result to that service.
- `run` is **not sandboxed**: an approved program can do anything your account can.
  Read the command before allowing it.
- The database `~/.jarvis/jarvis.db` is encrypted only after `--encrypt`. No biometric lock.
- The link token is kept in `~/.jarvis/token`. Delete that file to get a new link.
- Git commands and project tests ask first, because a project can contain code that runs.
- Deleting a memory does not erase the same words from old chat history.
- The server listens on this computer only and requires the token in the printed link.
- Voice uses your browser's speech service, which may send audio online.

## Code map
| Module | Purpose | Depends on |
|---|---|---|
| config.py | Settings and data folder | - |
| store.py | Memory, chats, tasks, audit (SQLite) | - |
| tools.py | Actions, risk flags, workspace limit | store, capabilities |
| offline.py | English and Roman Urdu commands | - |
| providers.py | AI adapter, routing | - |
| brain.py | Planning loop, approvals, fallback, privacy | offline, providers, tools |
| features/ | Calendar, study, developer, workflows, screen | tools, store |
| mcp.py | External MCP tools | tools |
| crypto.py, backup.py | Encryption and encrypted export | cryptography |
| autostart.py, build.py | Start at login, release file | - |
| server.py, web/ | Local interface | brain, store |
| capabilities.py | What is and is not supported | - |

Errors: tools return `Error: ...`; failed providers fall through to the next;
bad web requests get 400 or 403.

To add a tool: write a function in a `features/` module and `box.add(Tool(...))` it, setting
`sensitive` or `private`. Add a rule in offline.py for an offline command. Test with `python -m unittest discover -s tests`.

To update: replace the program folder. Your data in `~/.jarvis` is kept.
