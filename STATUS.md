# Feature status, version 0.2

"Tested" means automated tests passed on Linux, Python 3.13. Nothing is "Verified":
that needs use on your own devices.

## Evidence
- `python -m unittest discover -s tests`: 42 tests passed
- `mypy jarvis --ignore-missing-imports`: no issues in 21 files
- `node --check jarvis/web/app.js`: passed
- Headless Chromium against the running app: tasks, memory add/edit/delete, allow and deny,
  HTML injection attempt, calendar, workflow, screen reading (with a drawn image standing in
  for the screen), narrow screen; no console errors

AI and MCP tests used **local fake servers**. No real model or real MCP server has been tried.

| Area | Status | Notes |
|---|---|---|
| AI providers, routing, fallback, tool calls | Tested (fake) | |
| Chat, history, memory, tasks, reminders | Tested | |
| Offline commands, English and Roman Urdu | Tested | Newer commands are mostly English |
| Approvals, audit log, workspace limit | Tested | |
| Calendar, .ics import/export, briefing | Tested | No Google/Outlook sync; recurring events skipped |
| Study: PDF/DOCX, key points, plans, progress | Tested | |
| Study: summaries, notes, quizzes, slide outlines | Tested (fake) | Needs a model; quality untested |
| Developer: Python/web starters, tests, git | Tested | Model can write files; no APK or desktop app builds |
| GitHub | Partial | Only via approved `run git push`; not tested |
| Workflows, custom commands, wake words | Tested | |
| Self-review suggestions | Tested | Counts failures and repeats; it does not change itself |
| MCP client (stdio) | Tested (fake) | No HTTP MCP servers |
| Encryption, encrypted backup | Tested | Manual file transfer, no automatic sync |
| Screen reading | Tested (stand-in image) | Real screen picker untried; text only, no interface understanding |
| Single-file release (.pyz) | Tested | Needs Python installed |
| Close apps | Tested (simulated process) | |
| Start at login | Implemented | File contents tested; never run at a real login |
| Notifications | Implemented | Only while the page is open |
| Voice input, output, wake word | Implemented | No microphone here; not tested |
| Open apps, device information | Implemented | Not tested on a real desktop |
| Windows and macOS | Not tested | `.github/workflows/test.yml` will test them if pushed to GitHub; never run |
| Flutter shared app | Not started | No Flutter/Dart SDK here |
| Android app and APK | Not started | No Android SDK here |
| Native desktop apps and installers | Not started | |
| Keyboard, mouse, touch, system settings control | Not started | |
| Understanding other apps' notifications | Not started | |
| Background OS service, floating assistant | Not started | |
| Biometric login | Not started | |
| Local speech recognition, custom voices | Not started | Uses the browser's voices |
| Multi-agent | Not started | The specification asks only to allow it later |
