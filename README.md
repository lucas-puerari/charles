# Charles

**One local workspace for the work that needs you — and the agents that can do it.**

Charles brings merge requests, pull requests, Notion tasks, mentions and AI coding sessions into one console. See what needs attention, start an agent from the right context, take a quick action yourself or answer a question the agent could not decide alone. It runs on your machine and uses the logins you already have in your provider CLIs.

## What you can do

- **Triage one inbox.** Tasks, Code and Mentions have their own tabs, grouped by next action. The Code tab shows merge and pull requests (not assigned issues), with one row per request even when it has several problems. Search, filter by project, snooze, mark read and inspect details without switching tools.
- **Move code reviews forward.** See failing checks, review threads, conflicts, approval state and requests ready to merge. Approve, merge, update a branch or retry checks when the provider allows it.
- **Work with agents, not around them.** Launch Claude Code, Codex, opencode or pi from an inbox item or run an agent independently. Charles tracks sessions, usage and conversations (edits as diffs, the agent's task list); runs it starts use dedicated git worktrees, and a session's Changes tab shows what it changed there. Give agents reusable prompts and models, or schedule them to run automatically.
- **Answer sessions from the console.** The sessions Charles starts run in its own terminal (`tmux`): pick an option, allow or deny a permission, send a message or end the session from the console, and the run closes by itself once its turn is over. Start your own with `charles run claude` (or `pi`, `opencode`, with their usual arguments): it opens in your terminal as usual, and the console can answer it too. Sessions started any other way are not shown, nor counted in the usage.
- **See where the work and the money go.** **Analytics** shows, over 7, 30 or 90 days: what agents cost (API-equivalent) by day, project, model and CLI, how runs went by agent and prompt version with the latest failures, how the inbox moved per kind, how long decisions took, and the sessions that re-read the most context. Its **Trajectories** read the finished runs' conversations step by step: per agent how often steps failed, the same failure came back, someone had to step in or edit-and-check went round three times; the failures that recur across runs (paths, ids and numbers set aside, a lookup that only found nothing not counted); and each latest run as a strip of its steps.
- **Keep decisions with their context.** An agent can use `charles propose` to ask you to choose between options. “Your call” collects those decisions alongside sessions waiting for permission or an answer. Reply there and the agent continues with the answer.

## Features by provider

| Feature | GitLab | GitHub | Notion Tasks | Notion Documentation |
|---|---|---|---|---|
| Work in the inbox | Merge requests | Pull requests | Assigned tasks in selected statuses | — |
| What needs attention | Reviews, failed CI, changes, conflicts, ready to merge | Reviews, failed checks, changes, conflicts, ready to merge | Tasks assigned to you | — |
| Mentions and comments | Mentions on MRs and issues | Mentions on PRs and issues | Comments on tasks | Comments in documentation |
| Quick actions | Approve, merge, rebase, retry pipeline | Approve, merge, update branch, retry checks | Change task status, reply to comments | Reply to comments |
| Start an agent from an inbox item | Yes | Yes | Yes | From a comment |
| Context for agent runs | MR and project | PR and repository | Task | Configured documentation root |
| CLI used by Charles | `glab` | `gh` | `ntn` | `ntn` |

Actions depend on the item and the permissions available at its source. Notion Tasks and Notion Documentation are configured separately: choose a task database and statuses for the former, a root page for the latter. GitLab and GitHub support their configured hosts, including self-hosted instances. Assigned GitLab/GitHub issues are not shown as Code rows; mentions on issues still appear under Mentions.

**Across all providers:** the inbox, agent runs, schedules, prompts, “Your call” and session history belong to Charles, not to an individual integration. Claude Code, Codex, opencode and pi are agent CLIs, not inbox providers.

## Requirements

The minimum to run Charles (`charles serve` refuses to start without tmux):

| Requirement | Minimum | Why |
|---|---|---|
| macOS or Linux | | Agents run in tmux, which Windows lacks (WSL works as Linux) |
| `tmux` | 3.2 | Every agent session runs in Charles' terminal (`brew install tmux`) |
| Python | 3.12 | The backend |
| `uv` | | Installs and runs the backend |
| Node.js with `npm` | 20.9 | Builds the console (Next.js 16) |
| `git` | | Each run works in its own git worktree |
| At least one agent CLI | | `claude`, `codex`, `opencode` or `pi`, installed and logged in, to run agents |

Optional, per feature: the CLI of each provider you connect (`glab` for GitLab, `gh` for GitHub, `ntn` for Notion), already logged in. **Settings** shows what is missing for each one.

## Get started

Install and start locally:

```bash
make install   # Python and frontend dependencies, and the git hooks
make build     # build the console served by Charles
make serve     # http://127.0.0.1:7777
```

Open the console, go to **Settings**, enable your providers and select their workspace entry points. **Settings, System** shows whether Charles' terminal is ready (`tmux` 3.2 or later); **Settings, CLIs** turns each agent CLI on or off (one turned off is never read nor started). Under **Prompts** and **Agents**, create an agent to use from the inbox or on a schedule. For frontend development, run `make dev` in another terminal after `make serve` (console at `http://127.0.0.1:3000`). Run `make check` for lint and tests; `make` lists the other commands.

`make install` points git at `.githooks/`: before each commit the pre-commit hook runs `make backend-check` and/or `make frontend-check` for the sides the commit touches. Both are strict: ruff `ALL`, mypy strict, typescript-eslint `strictTypeChecked`, and 100% statement, branch, function and line coverage. `git commit --no-verify` skips it once.

## How Charles works

Charles talks to providers through their installed CLIs and existing logins; it does not store provider credentials. It reads agent session files for history and usage, and tracks the runs it starts. How full a session's context is comes from its last request, against the model's window as the catalogs Codex, opencode and pi keep on your machine list it (unknown models show the tokens alone). Claude Code and Codex record no cost: Charles prices their tokens with the same catalogs (API list prices, base tier), so a subscription's sessions show what they would cost on the API. Conversations are loaded on demand rather than stored in its database. A run gets its own git worktree; Charles keeps that worktree when removing it could lose uncommitted or unpushed work.

A schedule runs an agent every N minutes or daily at a local time, one run at a time: a time that comes while its previous run is still going is skipped. An interval can be kept to active hours (`07:00-20:00`, local, the end excluded) and any schedule to weekdays only: a time outside them moves to the next opening, and the interval restarts from there. **Run now** ignores both.

A schedule can also run only when something changed: give it a shell command whose output says what its agent works on (for a merge request watch, a `glab api` list of the open merge requests with their sha and update time). Before each scheduled time Charles runs it in the first workspace folder (60 s at most) and compares a sha256 of its output with the one from the schedule's last run. The time is skipped only when the output is the same, that run ended well, and it was less than 2 hours ago; a command that fails, times out or prints nothing counts as a change, so the run happens. The schedules list shows the last skip ("Last skipped 10:35: nothing changed"), which tells an idle check from a broken one. **Run now** never runs the command.

Runs and `charles run` sessions live on Charles' own tmux server (`tmux -L charles`), never your default one; attach to a run with `tmux -L charles attach -t charles-run-<id>`. Charles types into a session only when you ask from the console, only while its agent is not working, and never within a few seconds of someone typing in its terminal.

Charles listens on loopback by default and protects its API with a local token. **Use it on a trusted, single-user machine:** local processes and other local web servers can still access or receive that token. Agent runs act with your local permissions; they are not sandboxed from the API. So does a schedule's change command: it runs with `/bin/sh` as you, and is set through the same token-protected API. Codex runs start with `--approve-for-me`: Codex's own sandbox (workspace-write) applies, and its reviewer answers the approvals it would otherwise ask you for.

For the implementation layout, see [backend architecture](.doc/backend/architecture.md) and [frontend architecture](.doc/frontend/architecture.md). The [backend README](backend/README.md) points back to this guide.
