# Charles

A local console that puts your merge requests, pull requests, Notion tasks, mentions and AI coding sessions in one place, and lets you hand work to an agent.

## Features

- **One inbox** for GitLab, GitHub and Notion, grouped by next action: approve, merge, rebase, retry checks, reply.
- **Agents** (Claude Code, Codex, opencode, pi) started from an inbox item, on demand or on a schedule; answer their questions from the console.
- **Projects** view of every repository and worktree, with its sessions.
- **Analytics** on agent cost and run outcomes.

## Requirements

- macOS or Linux (Windows through WSL)
- `tmux` 3.2+, `git`, Python 3.12+ with `uv`, Node.js 20.9+
- At least one agent CLI, logged in: `claude`, `codex`, `opencode` or `pi`
- Optional, per integration: `glab` (GitLab), `gh` (GitHub), `ntn` (Notion)

## Quick start

```bash
make install   # dependencies and git hooks
make build     # build the console
make serve     # http://127.0.0.1:7777
```

Open **Integrations** to enable providers and agents, then add your workspace folders under **Preferences**. `make` lists every command; run `make check` before committing.

## Security

Charles talks to each provider through its CLI and your existing login, so it stores no provider credentials. The API listens only on `127.0.0.1` behind a local token. Agents run with your permissions and are not sandboxed: use Charles on a trusted, single-user machine. Each run gets its own git worktree and tmux session (`tmux -L charles`). Before a Claude Code run, Charles marks the repository as trusted in `~/.claude.json`, so that repository's hooks and MCP servers run.

Report vulnerabilities privately, see [SECURITY.md](SECURITY.md).

## Docs

[Backend architecture](.doc/backend/architecture.md) · [Frontend architecture](.doc/frontend/architecture.md)
