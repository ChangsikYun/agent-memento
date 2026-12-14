"""Command line interface for agent-memento.

Usage examples (run from your project folder):
    python -m memento init
    python -m memento remember "Deploy with `npm run deploy`, never `npm publish`" --kind gotcha --tag deploy
    python -m memento recall "deploy"
    python -m memento log "Chose Postgres over SQLite for concurrent writes" --kind decision
    python -m memento checkpoint --title "End of day — auth done"
    python -m memento resume
    python -m memento forget <memory-id> --yes
    python -m memento export --title "End of day — auth done"
    python -m memento serve        # MCP server on stdio for agent hosts
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .store import MementoStore


def _store() -> MementoStore:
    return MementoStore(Path.cwd())


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="memento",
        description="Local-first memory and checkpoints for AI agents.")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="Create .memento/ in the current folder.")

    r = sub.add_parser("remember", help="Save a fact, decision or gotcha.")
    r.add_argument("text", help="What should the next session remember?")
    r.add_argument("--kind", default="fact",
                   choices=["fact", "decision", "preference", "gotcha", "goal"])
    r.add_argument("--tag", action="append", default=[], help="Repeatable, e.g. --tag deploy")
    r.add_argument("--importance", type=int, default=3, help="1-5, default 3")
    r.add_argument("--pin", action="store_true",
                   help="Pin it: never decays, always first in a budgeted resume.")

    rc = sub.add_parser("recall", help="Find memories matching a query.")
    rc.add_argument("query")
    rc.add_argument("--limit", type=int, default=5)

    lg = sub.add_parser("log", help="Log a decision, progress, blocker or question.")
    lg.add_argument("text")
    lg.add_argument("--kind", default="progress",
                    choices=["decision", "progress", "blocker", "question"])

    cp = sub.add_parser("checkpoint", help="Write checkpoint.md + context.md.")
    cp.add_argument("--title", default="Checkpoint")

    rs = sub.add_parser("resume", help="Print the context pack for the next session.")
    rs.add_argument("query", nargs="?", default="")
    rs.add_argument("--budget", type=int, default=None, metavar="TOKENS",
                    help="Keep the pack within about this many tokens "
                         "(pinned memories first).")
    sub.add_parser("status", help="Show how many memories and log entries exist.")

    fg = sub.add_parser("forget", help="Delete one memory by id, with a log entry.")
    fg.add_argument("memory_id", help="The id shown by `recall` (a unique prefix works).")
    fg.add_argument("--yes", action="store_true",
                    help="Skip the confirmation prompt.")

    ex = sub.add_parser("export", help="Write a shareable one-page HTML checkpoint.")
    ex.add_argument("--title", default="Checkpoint")
    ex.add_argument("--output", default=None,
                    help="Output file, default .memento/checkpoint.html")

    for name, help_text in [("pin", "Pin a memory so it never decays."),
                            ("unpin", "Unpin a memory.")]:
        pp = sub.add_parser(name, help=help_text)
        pp.add_argument("memory_id",
                        help="The id shown by `recall` (a unique prefix works).")

    sub.add_parser(
        "serve",
        help="Run the MCP server on stdio (for Claude Code / Desktop).")

    args = p.parse_args(argv)
    store = _store()

    if args.cmd == "serve":
        # Like `init`, serving creates .memento/ if needed: an MCP host
        # starts the server before any CLI command has run.
        from .mcp_server import serve
        return serve(store)

    if args.cmd == "init":
        path = store.init()
        print(f"Initialized {path} — your agent now has a memory.")
        print("Try: python -m memento remember \"My project uses Python 3.12\" --kind fact")
        return 0

    if not store.exists:
        print("No .memento/ here yet. Run `python -m memento init` first.", file=sys.stderr)
        return 1

    if args.cmd == "remember":
        mem = store.remember(args.text, kind=args.kind, tags=args.tag,
                             importance=args.importance, pinned=args.pin)
        print(f"Saved [{mem.kind}] {mem.text}  (id: {mem.id})")
    elif args.cmd == "recall":
        found = store.recall(args.query, limit=args.limit)
        if not found:
            print(f"No memories match '{args.query}' yet.")
        for m in found:
            tags = f" [{', '.join(m.tags)}]" if m.tags else ""
            print(f"- ({m.kind}) {m.text}{tags}  (id: {m.id})")
    elif args.cmd == "log":
        e = store.log(args.text, kind=args.kind)
        print(f"Logged [{e['kind']}] {e['text']}")
    elif args.cmd == "checkpoint":
        path = store.checkpoint(title=args.title)
        print(f"Wrote {path} and .memento/context.md")
        print("Next session: run `python -m memento resume` and paste the output.")
    elif args.cmd == "resume":
        if args.budget is not None and args.budget < 10:
            p.error("--budget must be at least 10")
        print(store.context_pack(query=args.query,
                                 budget_tokens=args.budget))
    elif args.cmd in {"pin", "unpin"}:
        try:
            target = store.set_pinned(args.memory_id,
                                      pinned=args.cmd == "pin")
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if target is None:
            print(f"No memory with id '{args.memory_id}'. "
                  "Run `python -m memento recall <query>` to find the id.",
                  file=sys.stderr)
            return 1
        print(f"{'Pinned' if target.pinned else 'Unpinned'} "
              f"[{target.kind}] {target.text}  (id: {target.id})")
    elif args.cmd == "forget":
        matches = [m for m in store.all_memories()
                   if m.id == args.memory_id or m.id.startswith(args.memory_id)]
        if not matches:
            print(f"No memory with id '{args.memory_id}'. "
                  "Run `python -m memento recall <query>` to find the id.", file=sys.stderr)
            return 1
        if len(matches) > 1:
            print(f"Ambiguous id prefix '{args.memory_id}': {len(matches)} memories match. "
                  "Use the full id.", file=sys.stderr)
            return 1
        target = matches[0]
        if not args.yes:
            answer = input(f"Delete [{target.kind}] {target.text}? [y/N] ").strip().lower()
            if answer != "y":
                print("Cancelled — nothing was deleted.")
                return 0
        removed = store.forget(args.memory_id)
        print(f"Forgot [{removed.kind}] {removed.text}  (id: {removed.id})")
        print("The deletion was written to the log, so the history stays auditable.")
    elif args.cmd == "export":
        path = store.export_html(title=args.title, output=args.output)
        print(f"Wrote {path} — a single self-contained HTML file you can share.")
    elif args.cmd == "status":
        print(json.dumps(store.status(), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
