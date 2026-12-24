"""``charles`` command line: the platform server and its thin client."""

import argparse
from collections.abc import Sequence
import json
import logging
import os
from pathlib import Path
import secrets
import sys
from typing import Any
import urllib.parse

from charles.app.settings import Settings
from charles.app.settings import get_settings
from charles.integrations.agent_cli.launcher import RUN_ENV
from charles.integrations.agent_cli.launcher import RUN_TEMPLATES
from charles.integrations.tmux import client as tmux
from charles.interfaces.cli.client import Client
from charles.interfaces.cli.client import PlatformError

# Charles runs every agent in tmux: without it, it does not start.
_NO_TMUX = f"Charles needs tmux {'.'.join(map(str, tmux.MIN_VERSION))} or later: install it (brew install tmux)"


def cmd_serve(settings: Settings, _args: argparse.Namespace) -> int:
    """Run the platform (API, UI and background loops)."""
    import uvicorn  # ruff: ignore[import-outside-top-level]

    from charles.interfaces.rest.app import create_app  # ruff: ignore[import-outside-top-level]
    from charles.interfaces.rest.security import RemoteBindError  # ruff: ignore[import-outside-top-level]

    if not tmux.available():
        print(f"charles: {_NO_TMUX}", file=sys.stderr)
        return 2
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        app = create_app(settings)
    except RemoteBindError as exc:
        print(f"charles: {exc}", file=sys.stderr)
        return 2
    uvicorn.run(app, host=settings.host, port=settings.port, log_level="warning")
    return 0


def _print(data: Any, *, as_json: bool, render: Any) -> None:  # ruff: ignore[any-type]
    if as_json:
        print(json.dumps(data, separators=(",", ":")))
    else:
        render(data)


def cmd_run(settings: Settings, args: argparse.Namespace) -> int:
    """Start an agent CLI in Charles' terminal and show it here: the console can then answer it.

    Without tmux it is refused, as Charles needs it. A CLI turned off in Charles is
    refused, as the platform says: Charles would not see its session. Without the platform it starts anyway.
    """
    try:
        enabled = Client(settings).request("GET", "/api/runs/clis")
    except PlatformError:
        enabled = [args.cli]  # the platform is not running: nothing to ask, the session is found once it is
    if args.cli not in enabled:
        print(f"charles: {args.cli} is turned off in Charles (Integrations, CLIs)", file=sys.stderr)
        return 2
    argv = [args.cli, *args.args]
    env = {key: value for key, value in os.environ.items() if not key.startswith("TMUX")}
    if not tmux.available():
        print(f"charles: {_NO_TMUX}", file=sys.stderr)
        return 2
    name = f"{tmux.USER_PREFIX}{args.cli}-{secrets.token_hex(3)}"
    try:
        tmux.start(name, argv, cwd=str(Path.cwd()), env=env)
    except tmux.TerminalError as exc:
        print(f"charles: {exc}", file=sys.stderr)
        return 2
    attach = tmux.attach_argv(name)
    os.execvpe(attach[0], attach, env)  # ruff: ignore[start-process-with-no-shell] - replaces this process
    return 0  # reached only when exec is replaced (tests)


def _render_sessions(page: dict[str, Any]) -> None:
    for s in page["items"]:
        dot = "●" if s["online"] else "○"
        print(f"{dot} {s['cli']:<9} {s['status']:<8} {s['project_dir'] or '-'}  {s['title'] or ''}")
    print(f"{len(page['items'])}/{page['total']}")


def cmd_sessions(settings: Settings, args: argparse.Namespace) -> int:
    """List sessions known to the platform."""
    query = f"?limit={args.limit}" + ("&online=true" if args.online else "")
    _print(Client(settings).request("GET", f"/api/sessions{query}"), as_json=args.json, render=_render_sessions)
    return 0


def _render_insights(data: dict[str, Any]) -> None:
    t = data["totals"]
    print(f"last {data['days']} days · online {data['online']}")
    print(f"sessions {t['sessions']} · requests {t['requests']} · turns {t['turns']}")
    print(f"tokens out {t['tokens_out']:,} · cache read {t['cache_read']:,} · cache write {t['cache_write']:,}")
    for s in data["top_sessions"][:5]:
        print(f"  {s['share']:6.1%}  {s['cli']:<8} {s['turns']:>6} turns  {s['title'] or s['project_dir']}")


def cmd_insights(settings: Settings, args: argparse.Namespace) -> int:
    """Usage overview."""
    _print(
        Client(settings).request("GET", f"/api/insights?days={args.days}"), as_json=args.json, render=_render_insights
    )
    return 0


def cmd_conversation(settings: Settings, args: argparse.Namespace) -> int:
    """Read a page of a session conversation."""
    path = f"/api/sessions/{args.session_id}/conversation?offset={args.offset}&limit={args.limit}"
    data = Client(settings).request("GET", path)
    _print(
        data,
        as_json=args.json,
        render=lambda page: [print(entry) for entry in page["items"]] if page["available"] else print(page["reason"]),
    )
    return 0


def cmd_prompt(settings: Settings, args: argparse.Namespace) -> int:
    """Read a versioned prompt, its history, or restore one of its versions."""
    client = Client(settings)
    path = f"/api/prompts/{args.id}"
    if args.action == "show":
        data = client.request("GET", path)
        _print(data, as_json=args.json, render=lambda p: print(f"{p['name']} v{p['version']}\n{p['body']}"))
    elif args.action == "history":
        data = client.request("GET", f"{path}/revisions")
        _print(
            data,
            as_json=args.json,
            render=lambda revisions: [print(f"v{r['version']}: {r['reason'] or '-'}") for r in revisions],
        )
    else:
        data = client.request("POST", f"{path}/revisions/{args.version}/restore")
        print(f"v{data['version']}")
    return 0


# Spaces around it: "Rename to Config::load" is a label, not a label and a detail.
OPTION_SEPARATOR = " :: "


def _option(raw: str) -> dict[str, str | None]:
    """``"Label :: what it means"`` as ``{label, detail}``; no separator: a label alone."""
    label, _, detail = raw.partition(OPTION_SEPARATOR)
    return {"label": label.strip(), "detail": detail.strip() or None}


def cmd_propose(settings: Settings, args: argparse.Namespace) -> int:
    """Leave a decision to the user with options to pick from (shown in the console)."""
    run = os.environ.get(RUN_ENV, "")
    run_id = int(run) if run.isdigit() else None
    if not args.url and run_id is None:
        print(
            "Give the thread URL (a merge request or pull request comment): outside a Charles run there is "
            "nothing else to attach it to.",
            file=sys.stderr,
        )
        return 2
    options: list[dict[str, Any]] = [_option(o) for o in args.option]
    if args.approve:
        number, ref, sha = args.approve
        if not number.isdigit() or not 1 <= int(number) <= len(options):
            print(f"--approve: the option number goes from 1 to {len(options)}", file=sys.stderr)
            return 2
        options[int(number) - 1]["action"] = {"kind": "approve", "ref": ref, "sha": sha}
    body = {
        "url": args.url,
        "title": args.title,
        "reason": args.reason,
        "options": options,
        "recommended": args.recommend,
        "run_id": run_id,
        "again": args.again,
    }
    data = Client(settings).request("POST", "/api/proposals", body)
    _print(data, as_json=args.json, render=lambda p: print(f"proposal {p['id']} ({p['status']})"))
    return 0


def _decided(row: dict[str, Any]) -> str:
    """A closed proposal's lines: what it was about, then each message, the user's answers and how it closed."""
    lines = [f"{row['id']} {row['ref']} {row['title']}"]
    lines += [f"  {m['role']}: {' '.join(str(m['text']).split())[:300]}" for m in row["messages"]]
    return "\n".join(lines)


def cmd_proposal(settings: Settings, args: argparse.Namespace) -> int:
    """List proposals (active, or the decisions taken with ``--closed``), park one on someone else, or close one."""
    client = Client(settings)
    if args.action == "list":
        if args.closed:
            query = urllib.parse.urlencode({k: v for k, v in (("ref", args.ref), ("project", args.project)) if v})
            data = client.request("GET", f"/api/proposals?closed=true{'&' + query if query else ''}")
            _print(data, as_json=args.json, render=lambda rows: [print(_decided(p)) for p in rows])
            return 0
        data = client.request("GET", "/api/proposals")
        _print(
            data,
            as_json=args.json,
            render=lambda rows: [print(f"{p['id']} {p['status']:<8} {p['ref']} {p['title']}") for p in rows],
        )
        return 0
    if args.action == "wait":
        data = client.request("POST", f"/api/proposals/{args.id}/wait", {"on": args.on})
        print(f"proposal {data['id']} {data['status']}")
        return 0
    data = client.request("POST", f"/api/proposals/{args.id}/resolve", {"summary": args.summary, "by": "agent"})
    print(f"proposal {data['id']} {data['status']}")
    return 0


def cmd_draft(settings: Settings, args: argparse.Namespace) -> int:
    """Save the reply this run drafted on its inbox item, for the user to edit and send (never posts it)."""
    run = os.environ.get(RUN_ENV, "")
    if not run.isdigit():
        print(
            "charles draft works inside a Charles run: the draft goes on the item the run started from.",
            file=sys.stderr,
        )
        return 2
    text = sys.stdin.read() if args.text == "-" else args.text
    if not text.strip():
        print("The draft is empty.", file=sys.stderr)
        return 2
    Client(settings).request("POST", "/api/inbox/drafts", {"run_id": int(run), "text": text.strip()})
    print("draft saved: the user reviews and sends it")
    return 0


def cmd_review_clean(settings: Settings, args: argparse.Namespace) -> int:
    """Say this review found nothing to report on the head commit it read: the user is offered Approve."""
    run = os.environ.get(RUN_ENV, "")
    if not run.isdigit():
        print("charles review-clean works inside a Charles run that reviews a merge request.", file=sys.stderr)
        return 2
    Client(settings).request("POST", f"/api/runs/{run}/clean", {"sha": args.sha.strip()})
    print("review marked clean: the user is offered Approve while the head is this commit")
    return 0


def _add_proposal_commands(sub: Any) -> None:  # ruff: ignore[any-type]
    """``charles propose`` (agents leave a decision to the user) and ``charles proposal list|resolve``."""
    propose = sub.add_parser("propose", help="leave a decision to the user, with options to pick from")
    propose.add_argument(
        "url",
        nargs="?",
        help="Thread URL (GitLab …/-/merge_requests/<iid>#note_<id>, GitHub …/pull/<n>#discussion_r<id>), "
        "or a link to show; "
        "optional inside a Charles run, where the proposal belongs to the run",
    )
    propose.add_argument("--title", required=True, help="what to decide, a few words")
    propose.add_argument("--reason", required=True, help="why it needs the user")
    propose.add_argument(
        "--option",
        action="append",
        required=True,
        help=f"an option, 1 to 4: 'Label{OPTION_SEPARATOR}what choosing it means' (the detail is optional); "
        "the console always adds Decline (close it, no session), so do not add a 'not now' or 'ignore' option",
    )
    propose.add_argument("--recommend", type=int, help="the option you recommend, from 1")
    propose.add_argument(
        "--approve",
        nargs=3,
        metavar=("OPTION", "REF", "SHA"),
        help="picking OPTION (from 1) alone makes Charles approve the GitLab merge request REF "
        "(group/project!iid) at SHA (the full head sha) and close the proposal, with no session",
    )
    propose.add_argument(
        "--again",
        metavar="WHAT_CHANGED",
        help="ask again on a thread whose decision was already taken (proposing there is refused otherwise, "
        "with that decision): what changed since, such as a new reviewer comment",
    )
    propose.add_argument("--json", action="store_true")
    propose.set_defaults(func=cmd_propose)

    draft = sub.add_parser("draft", help="save the reply this run drafted, for the user to send")
    draft.add_argument("text", help="the reply, or - to read it from stdin")
    draft.set_defaults(func=cmd_draft)

    clean = sub.add_parser(
        "review-clean", help="say this review found nothing to report, so the user is offered Approve"
    )
    clean.add_argument("--sha", required=True, help="the full head commit id you reviewed")
    clean.set_defaults(func=cmd_review_clean)

    proposal = sub.add_parser("proposal", help="list or resolve proposals")
    proposal_sub = proposal.add_subparsers(dest="action", required=True)
    listing = proposal_sub.add_parser("list", help="the active proposals, or with --closed the decisions taken")
    listing.add_argument("--closed", action="store_true", help="decisions already taken, newest first, with answers")
    listing.add_argument("--ref", help="with --closed: only this merge request (group/project!iid)")
    listing.add_argument("--project", help="with --closed: only this project (group/project)")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=cmd_proposal)
    wait = proposal_sub.add_parser(
        "wait", help="what is left belongs to someone else (a merge, a release): out of the user's way until then"
    )
    wait.add_argument("id", type=int)
    wait.add_argument("--on", required=True, help="who must do what, one line (e.g. 'merge of group/app!156')")
    wait.set_defaults(func=cmd_proposal)
    done = proposal_sub.add_parser("resolve")
    done.add_argument("id", type=int)
    done.add_argument("--summary", help="what you did, one line")
    done.set_defaults(func=cmd_proposal)


def parser() -> argparse.ArgumentParser:
    """Argument parser."""
    p = argparse.ArgumentParser(prog="charles", description="Coordinate AI coding agents from one place.")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="run the platform").set_defaults(func=cmd_serve)

    run = sub.add_parser(
        "run",
        help="start an agent CLI in Charles' terminal, so the console can answer it",
        description="Start an agent CLI in Charles' terminal (tmux) and show it here: you work in it as usual, "
        "and the console can answer its questions and send it messages. Detach with Ctrl-b d; it keeps running.",
    )
    run.add_argument("cli", choices=sorted(RUN_TEMPLATES), help="the agent CLI")
    run.add_argument("args", nargs=argparse.REMAINDER, help="its arguments, as you would pass them to it")
    run.set_defaults(func=cmd_run)

    s = sub.add_parser("sessions", help="list agent sessions")
    s.add_argument("--online", action="store_true")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_sessions)

    i = sub.add_parser("insights", help="token usage overview")
    i.add_argument("--days", type=int, default=30)
    i.add_argument("--json", action="store_true")
    i.set_defaults(func=cmd_insights)

    conversation = sub.add_parser("conversation", help="read a session conversation")
    conversation.add_argument("session_id", type=int)
    conversation.add_argument("--offset", type=int, default=0)
    conversation.add_argument("--limit", type=int, default=200)
    conversation.add_argument("--json", action="store_true")
    conversation.set_defaults(func=cmd_conversation)

    _add_proposal_commands(sub)

    prompt = sub.add_parser("prompt", help="read prompts or restore a version")
    prompt_sub = prompt.add_subparsers(dest="action", required=True)
    for action in ("show", "history", "restore"):
        command = prompt_sub.add_parser(action)
        command.add_argument("id", type=int)
        if action in {"show", "history"}:
            command.add_argument("--json", action="store_true")
        if action == "restore":
            command.add_argument("version", type=int)
        command.set_defaults(func=cmd_prompt)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point."""
    args = parser().parse_args(argv)
    try:
        return int(args.func(get_settings(), args))
    except PlatformError as exc:
        print(f"charles: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
