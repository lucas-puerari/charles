# Charles

A local console for the work that needs you, and for the AI agents that can do it.

## What it is

Charles runs on your machine and puts merge requests, pull requests, Notion tasks, mentions and AI coding sessions in one place. You see what needs attention, act on it yourself or hand it to an agent.

## What it does

- **One inbox:** tasks, code reviews and mentions from GitLab, GitHub and Notion, grouped by next action.
- **Quick actions:** approve, merge, rebase or retry checks; change a task's status; reply to comments.
- **Agents:** start Claude Code, Codex, opencode or pi from an inbox item, on demand or on a schedule.
- **Needs you:** answer an agent's questions and permission requests from the console, and it carries on.
- **Projects:** every repository you work in, main checkout or git worktree, with its sessions running and waiting
  for you; one click lists its sessions.
- **Analytics:** agent cost, run outcomes and recurring failures over 7, 30 or 90 days.

## How it works

- **Uses your CLIs:** it talks to each provider through its CLI and your existing login, so it never stores provider credentials.
- **Isolated runs:** each agent run gets its own git worktree and its own tmux session (`tmux -L charles`), which you can attach to.
- **Bounded scheduled runs:** a schedule can give its runs a longest time; a run still going past it is closed as failed with its last screen, so a hung CLI or network call does not hold the schedule for hours.
- **Local storage:** inbox state, runs, schedules and prompts live in a local database; history and usage are read from the agents' session files, and each conversation is also kept there, compressed, so it outlives the CLI deleting its files (Claude Code does after 30 days). A session the console does not show loses its copy after 180 days (`CHARLES_TRANSCRIPT_RETENTION_DAYS`, 0 keeps all).
- **Trusted repositories:** before a Claude Code run, Charles marks its repository trusted in `~/.claude.json` (`hasTrustDialogAccepted`), so the run never stops at "Do you trust this folder?". That lets the repository's Claude Code settings (hooks, MCP servers) run, as opening it with `claude` and answering yes would.
- **Local token:** the API listens on `127.0.0.1:7777` behind a local token. Agents act with your permissions and are not sandboxed, so use Charles on a trusted, single-user machine.

## Requirements

Required:

| Tool | Version | Why |
| --- | --- | --- |
| macOS or Linux | | Windows works only through WSL |
| `tmux` | 3.2+ | Every agent session runs in it |
| Python and `uv` | 3.12+ | Backend |
| Node.js and `npm` | 20.9+ | Builds the console |
| `git` | | One worktree per run |
| One agent CLI | | `claude`, `codex`, `opencode` or `pi`, installed and logged in |

Optional, one per integration you enable (installed and logged in):

| Integration | CLI |
| --- | --- |
| GitLab | `glab` |
| GitHub | `gh` |
| Notion (tasks and docs) | `ntn` |

The **Integrations** page shows what is missing for each one.

## Get started

```bash
make install   # dependencies and git hooks
make build     # build the console
make serve     # http://127.0.0.1:7777
```

Then open **Integrations**, enable your providers and agent CLIs, and add your workspace folders under **Preferences**. Run `make check` before committing; `make` lists every command.

Details: [backend architecture](.doc/backend/architecture.md), [frontend architecture](.doc/frontend/architecture.md).
