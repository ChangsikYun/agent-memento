"""MCP server for agent-memento — `memento serve`.

A Model Context Protocol server over stdio, standard library only.
It exposes the same ``.memento/`` store the CLI uses as MCP tools, so
Claude Code, Claude Desktop, or any MCP host can remember and recall
without copy-pasting CLI output:

- ``memento_remember(text, kind, tags, importance, pinned)``
- ``memento_recall(query, limit)``
- ``memento_log(text, kind)``
- ``memento_checkpoint(title)``
- ``memento_context_pack(query, budget_tokens)``

Transport: newline-delimited JSON-RPC 2.0 on stdin/stdout, as the MCP
stdio transport specifies. Diagnostics go to stderr only — stdout is
reserved for protocol messages. No network, no API key, no new storage
format: the tools read and write exactly the same ``memories.jsonl`` /
``log.jsonl`` / ``checkpoint.md`` files as the CLI.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TextIO

from . import __version__
from .store import MementoStore

# The MCP revision this server implements. When a client asks for a
# different revision in `initialize`, we answer with theirs if we can
# speak it (the tool surface used here is stable across revisions).
PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict] = [
    {
        "name": "memento_remember",
        "description": (
            "Save something the next session must remember: a fact, "
            "decision, preference, gotcha, or goal. Stored in "
            ".memento/memories.jsonl, shared with the CLI."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string",
                         "description": "What to remember."},
                "kind": {"type": "string",
                         "enum": ["fact", "decision", "preference",
                                  "gotcha", "goal"],
                         "default": "fact"},
                "tags": {"type": "array", "items": {"type": "string"},
                         "default": []},
                "importance": {"type": "integer", "minimum": 1,
                               "maximum": 5, "default": 3,
                               "description": "1 (nice to know) to 5 (never forget)."},
                "pinned": {"type": "boolean", "default": False,
                           "description": "Never decays; first in a budgeted pack."},
            },
            "required": ["text"],
        },
    },
    {
        "name": "memento_recall",
        "description": (
            "Find saved memories matching a query. Keyword overlap, "
            "importance, and recency — no black box. Returns nothing "
            "rather than inventing a memory."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "memento_log",
        "description": (
            "Log what happened: a decision, progress, a blocker, or an "
            "open question. Stored in .memento/log.jsonl."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "kind": {"type": "string",
                         "enum": ["decision", "progress", "blocker",
                                  "question"],
                         "default": "progress"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "memento_checkpoint",
        "description": (
            "Write .memento/checkpoint.md and .memento/context.md: "
            "goals, key decisions, done work, open questions, memories."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "default": "Checkpoint"},
            },
        },
    },
    {
        "name": "memento_context_pack",
        "description": (
            "Get the compact context pack to start a session with: the "
            "latest checkpoint, or memories recalled for a query."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "default": ""},
                "budget_tokens": {"type": "integer", "minimum": 10,
                                  "description": "Keep the pack within about this many tokens."},
            },
        },
    },
]


def _text_result(text: str, is_error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}],
            "isError": is_error}


def _require_str(args: dict, name: str) -> str:
    value = args.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"argument {name!r} must be a non-empty string")
    return value


def call_tool(store: MementoStore, name: str, args: dict) -> dict:
    """Run one MCP tool against the store. Returns an MCP result dict.

    Raises KeyError for an unknown tool name; argument and store
    problems come back as an ``isError`` result the agent can read.
    """
    if name not in {t["name"] for t in TOOLS}:
        raise KeyError(name)
    if not isinstance(args, dict):
        return _text_result("arguments must be a JSON object", is_error=True)
    try:
        if name == "memento_remember":
            tags = args.get("tags") or []
            if not isinstance(tags, list) or not all(
                    isinstance(t, str) for t in tags):
                raise ValueError("argument 'tags' must be a list of strings")
            importance = args.get("importance", 3)
            if not isinstance(importance, int) or isinstance(importance, bool):
                raise ValueError("argument 'importance' must be an integer 1-5")
            pinned = args.get("pinned", False)
            if not isinstance(pinned, bool):
                raise ValueError("argument 'pinned' must be a boolean")
            mem = store.remember(_require_str(args, "text"),
                                 kind=args.get("kind", "fact"),
                                 tags=tags, importance=importance,
                                 pinned=pinned)
            return _text_result(
                f"Saved [{mem.kind}] {mem.text}  (id: {mem.id})")
        if name == "memento_recall":
            limit = args.get("limit", 5)
            if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
                raise ValueError("argument 'limit' must be a positive integer")
            query = _require_str(args, "query")
            found = store.recall(query, limit=limit)
            if not found:
                return _text_result(f"No memories match '{query}' yet.")
            lines = []
            for m in found:
                tags = f" [{', '.join(m.tags)}]" if m.tags else ""
                lines.append(f"- ({m.kind}) {m.text}{tags}  (id: {m.id})")
            return _text_result("\n".join(lines))
        if name == "memento_log":
            entry = store.log(_require_str(args, "text"),
                              kind=args.get("kind", "progress"))
            return _text_result(f"Logged [{entry['kind']}] {entry['text']}")
        if name == "memento_checkpoint":
            title = args.get("title", "Checkpoint")
            if not isinstance(title, str) or not title.strip():
                raise ValueError("argument 'title' must be a non-empty string")
            path = store.checkpoint(title=title)
            return _text_result(
                f"Wrote {path} and .memento/context.md")
        if name == "memento_context_pack":
            query = args.get("query", "")
            if not isinstance(query, str):
                raise ValueError("argument 'query' must be a string")
            budget = args.get("budget_tokens")
            if budget is not None and (not isinstance(budget, int)
                                       or isinstance(budget, bool)
                                       or budget < 10):
                raise ValueError(
                    "argument 'budget_tokens' must be an integer >= 10")
            return _text_result(store.context_pack(
                query=query, budget_tokens=budget))
    except ValueError as exc:
        return _text_result(str(exc), is_error=True)
    raise KeyError(name)  # unreachable: name checked above


def handle_message(store: MementoStore, message: dict) -> dict | None:
    """Handle one JSON-RPC message. Returns a response dict, or None
    for notifications (which must not be answered)."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    def result(payload: dict) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": payload}

    def error(code: int, text: str) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id,
                "error": {"code": code, "message": text}}

    if not isinstance(method, str):
        return error(-32600, "Invalid Request: missing method")
    if method.startswith("notifications/"):
        return None
    if msg_id is None:
        # A request without an id is a notification; never answer it.
        return None
    if method == "initialize":
        requested = params.get("protocolVersion")
        return result({
            "protocolVersion": requested if isinstance(requested, str)
                               else PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "agent-memento",
                           "version": __version__},
        })
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str):
            return error(-32602, "Invalid params: missing tool name")
        try:
            return result(call_tool(store, name,
                                    params.get("arguments") or {}))
        except KeyError:
            return error(-32602, f"Unknown tool: {name}")
    return error(-32601, f"Method not found: {method}")


def serve(store: MementoStore,
          infile: TextIO | None = None,
          outfile: TextIO | None = None) -> int:
    """Serve MCP over stdio until stdin closes. Returns an exit code."""
    infile = infile if infile is not None else sys.stdin
    outfile = outfile if outfile is not None else sys.stdout
    store.init()
    print(f"agent-memento {__version__} MCP server on stdio "
          f"(store: {store.dir})", file=sys.stderr)
    for line in infile:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            response: dict | None = {
                "jsonrpc": "2.0", "id": None,
                "error": {"code": -32700, "message": "Parse error"}}
        else:
            if not isinstance(message, dict):
                response = {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32600,
                                      "message": "Invalid Request"}}
            else:
                response = handle_message(store, message)
        if response is not None:
            outfile.write(json.dumps(response, ensure_ascii=False) + "\n")
            outfile.flush()
    return 0


def main() -> int:
    return serve(MementoStore(Path.cwd()))


if __name__ == "__main__":
    raise SystemExit(main())
