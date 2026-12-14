"""Local-first memory store for AI agents.

Everything is plain text on purpose:
- ``memories.jsonl`` — one JSON object per line, easy to diff and grep
- ``log.jsonl`` — decisions, progress, blockers and open questions
- ``checkpoint.md`` / ``context.md`` — human-readable summaries

No database, no network, no API key needed for the core.
"""
from __future__ import annotations

import json
import math
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from html import escape
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9가-힣]+", text.lower()))


def estimate_tokens(text: str) -> int:
    """Rough token estimate: about four characters per token.

    Deliberately dependency-free and conservative enough for sizing a
    context pack; it is an estimate, not a tokenizer.
    """
    return max(1, math.ceil(len(text) / 4))


@dataclass
class Memory:
    id: str
    text: str
    kind: str = "fact"
    tags: list[str] = field(default_factory=list)
    importance: int = 3
    created_at: str = field(default_factory=_now)
    pinned: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


class MementoStore:
    """A tiny store rooted at ``<project>/.memento``."""

    def __init__(self, root: Path | str = "."):
        self.root = Path(root)
        self.dir = self.root / ".memento"
        self.memories_file = self.dir / "memories.jsonl"
        self.log_file = self.dir / "log.jsonl"
        self.checkpoint_file = self.dir / "checkpoint.md"
        self.context_file = self.dir / "context.md"
        self.html_file = self.dir / "checkpoint.html"

    # -- setup ---------------------------------------------------------
    def init(self) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.memories_file.touch(exist_ok=True)
        self.log_file.touch(exist_ok=True)
        return self.dir

    @property
    def exists(self) -> bool:
        return self.dir.exists()

    # -- memories ------------------------------------------------------
    def remember(self, text: str, kind: str = "fact",
                 tags: list[str] | None = None, importance: int = 3,
                 pinned: bool = False) -> Memory:
        text = text.strip()
        if not text:
            raise ValueError("memory text must not be empty")
        if kind not in {"fact", "decision", "preference", "gotcha", "goal"}:
            raise ValueError(f"unknown kind: {kind}")
        mem = Memory(id=uuid.uuid4().hex[:12], text=text, kind=kind,
                     tags=tags or [], importance=max(1, min(5, importance)),
                     pinned=bool(pinned))
        self.init()
        with self.memories_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(mem.to_dict(), ensure_ascii=False) + "\n")
        return mem

    def all_memories(self) -> list[Memory]:
        if not self.memories_file.exists():
            return []
        out: list[Memory] = []
        for line in self.memories_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(Memory(**json.loads(line)))
            except (TypeError, ValueError):
                continue
        return out

    @staticmethod
    def effective_importance(mem: Memory,
                             now: datetime | None = None) -> float:
        """Importance after age decay (90-day half-life).

        Pinned memories never decay. Unparseable or future timestamps
        are treated as fresh rather than punished.
        """
        if mem.pinned:
            return float(mem.importance)
        try:
            created = datetime.fromisoformat(
                mem.created_at.replace("Z", "+00:00"))
        except (AttributeError, ValueError):
            return float(mem.importance)
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        age_days = max(
            0.0, ((now or datetime.now(timezone.utc)) - created).total_seconds()
            / 86400)
        return mem.importance * (0.5 ** (age_days / 90))

    def recall(self, query: str, limit: int = 5) -> list[Memory]:
        """Keyword recall, ranked by overlap, importance and recency.

        Deliberately simple and explainable: no embeddings, no black box.
        A match you can explain is a match you can trust in an audit.
        """
        query_words = _words(query)
        scored: list[tuple[float, int, Memory]] = []
        memories = self.all_memories()
        for idx, mem in enumerate(memories):
            hay = _words(mem.text + " " + " ".join(mem.tags) + " " + mem.kind)
            overlap = len(query_words & hay)
            if query_words and overlap == 0:
                continue
            # overlap matters most, then pinning, decayed importance,
            # then recency
            score = (overlap * 10 + (5 if mem.pinned else 0)
                     + self.effective_importance(mem) + idx * 0.01)
            scored.append((score, idx, mem))
        scored.sort(key=lambda t: t[0], reverse=True)
        return [m for _, _, m in scored[:limit]]

    def set_pinned(self, memory_id: str, pinned: bool) -> Memory | None:
        """Pin or unpin one memory by id (unique prefix works)."""
        memory_id = memory_id.strip()
        if not memory_id:
            raise ValueError("memory id must not be empty")
        memories = self.all_memories()
        matches = [m for m in memories
                   if m.id == memory_id or m.id.startswith(memory_id)]
        if len(matches) > 1:
            raise ValueError(
                f"ambiguous id prefix {memory_id!r}: matches {len(matches)} memories, "
                "use the full id shown by `recall`")
        if not matches:
            return None
        target = matches[0]
        target.pinned = bool(pinned)
        self.init()
        with self.memories_file.open("w", encoding="utf-8") as f:
            for m in memories:
                f.write(json.dumps(m.to_dict(), ensure_ascii=False) + "\n")
        return target

    def forget(self, memory_id: str) -> Memory | None:
        """Delete one memory by id (a unique prefix is enough).

        Deletion is explicit and audited: the removed text is written to
        the log as a progress entry, so the history shows *that* something
        was forgotten, even though the memory itself is gone.
        Returns the deleted memory, or None when no id matches.
        """
        memory_id = memory_id.strip()
        if not memory_id:
            raise ValueError("memory id must not be empty")
        memories = self.all_memories()
        matches = [m for m in memories
                   if m.id == memory_id or m.id.startswith(memory_id)]
        if len(matches) > 1:
            raise ValueError(
                f"ambiguous id prefix {memory_id!r}: matches {len(matches)} memories, "
                "use the full id shown by `recall`")
        if not matches:
            return None
        removed = matches[0]
        kept = [m for m in memories if m.id != removed.id]
        self.init()
        with self.memories_file.open("w", encoding="utf-8") as f:
            for m in kept:
                f.write(json.dumps(m.to_dict(), ensure_ascii=False) + "\n")
        self.log(f"Forgot memory {removed.id}: {removed.text}", kind="progress")
        return removed

    # -- log -----------------------------------------------------------
    def log(self, text: str, kind: str = "progress") -> dict:
        if kind not in {"decision", "progress", "blocker", "question"}:
            raise ValueError(f"unknown log kind: {kind}")
        entry = {"id": uuid.uuid4().hex[:12], "kind": kind,
                 "text": text.strip(), "created_at": _now()}
        if not entry["text"]:
            raise ValueError("log text must not be empty")
        self.init()
        with self.log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def all_logs(self) -> list[dict]:
        if not self.log_file.exists():
            return []
        out = []
        for line in self.log_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        return out

    # -- checkpoint / resume ------------------------------------------
    def checkpoint(self, title: str = "Checkpoint") -> Path:
        self.init()
        memories = self.all_memories()
        logs = self.all_logs()
        lines = [f"# {title}", "", f"_Saved: {_now()} (UTC)_", "",
                 "## Goals", ""]
        for m in memories:
            if m.kind == "goal":
                lines.append(f"- {m.text}")
        lines += ["", "## Key decisions", ""]
        for e in logs:
            if e["kind"] == "decision":
                lines.append(f"- {e['text']}")
        lines += ["", "## What is done", ""]
        for e in logs:
            if e["kind"] == "progress":
                lines.append(f"- {e['text']}")
        lines += ["", "## Open questions / blockers", ""]
        for e in logs:
            if e["kind"] in {"blocker", "question"}:
                lines.append(f"- **{e['kind']}**: {e['text']}")
        lines += ["", "## Memories", ""]
        for m in memories:
            tags = f" [{', '.join(m.tags)}]" if m.tags else ""
            lines.append(f"- ({m.kind}) {m.text}{tags}")
        self.checkpoint_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.context_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.checkpoint_file

    def export_html(self, title: str = "Checkpoint",
                    output: Path | str | None = None) -> Path:
        """Write a self-contained one-page HTML checkpoint to share.

        No external assets, no JavaScript: a single file you can send to a
        teammate or open in a browser. The checkpoint is regenerated first
        so the HTML never goes stale.
        """
        self.checkpoint(title=title)
        out = Path(output) if output else self.html_file
        out.parent.mkdir(parents=True, exist_ok=True)
        memories = self.all_memories()
        logs = self.all_logs()

        def section(heading: str, items: list[str]) -> str:
            if not items:
                return ""
            lis = "".join(f"<li>{escape(i)}</li>" for i in items)
            return f"<h2>{escape(heading)}</h2><ul>{lis}</ul>"

        body = "".join([
            section("Goals", [m.text for m in memories if m.kind == "goal"]),
            section("Key decisions", [e["text"] for e in logs if e["kind"] == "decision"]),
            section("What is done", [e["text"] for e in logs if e["kind"] == "progress"]),
            section("Open questions / blockers",
                    [f"{e['kind']}: {e['text']}" for e in logs
                     if e["kind"] in {"blocker", "question"}]),
            section("Memories", [
                f"({m.kind}) {m.text}" + (f" [{', '.join(m.tags)}]" if m.tags else "")
                for m in memories]),
        ])
        doc = (
            "<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<title>{escape(title)} — agent-memento</title>\n"
            "<style>body{font-family:system-ui,sans-serif;max-width:720px;margin:2rem auto;"
            "padding:0 1rem;line-height:1.6;color:#1a1a1a}h1{font-size:1.6rem}"
            "h2{font-size:1.15rem;margin-top:1.5rem}li{margin:.25rem 0}"
            ".meta{color:#666;font-size:.9rem}</style>\n</head>\n<body>\n"
            f"<h1>{escape(title)}</h1>\n"
            f"<p class=\"meta\">Exported {_now()} (UTC) by agent-memento.</p>\n"
            f"{body}\n</body>\n</html>\n"
        )
        out.write_text(doc, encoding="utf-8")
        return out

    def context_pack(self, query: str = "", limit: int = 8,
                     budget_tokens: int | None = None) -> str:
        """Build the compact pack to paste into the next agent session.

        With ``budget_tokens``, the pack is built from the store in
        priority order — pinned memories, then recalled/top memories,
        then open blockers/questions and recent decisions — and lines
        are added only while the estimated size stays in budget.
        Without a budget, the previous behaviour is unchanged.
        """
        if budget_tokens is None:
            parts = ["# Memento — context pack", ""]
            if self.checkpoint_file.exists():
                parts.append(self.checkpoint_file.read_text(encoding="utf-8"))
            elif query:
                parts.append("## Recalled memories")
                for m in self.recall(query, limit=limit):
                    parts.append(f"- ({m.kind}) {m.text}")
            else:
                parts.append("## Memories")
                for m in self.all_memories()[-limit:]:
                    parts.append(f"- ({m.kind}) {m.text}")
            return "\n".join(parts)

        if budget_tokens < 10:
            raise ValueError("budget_tokens must be at least 10")
        memories = self.all_memories()
        pinned = [m for m in memories if m.pinned]
        pinned.sort(key=lambda m: m.importance, reverse=True)
        pinned_ids = {m.id for m in pinned}
        if query:
            rest = [m for m in self.recall(query, limit=max(limit, len(memories)))
                    if m.id not in pinned_ids]
        else:
            rest = [m for m in memories if m.id not in pinned_ids]
            rest.sort(key=self.effective_importance, reverse=True)
            rest = rest[:limit]
        logs = self.all_logs()
        open_items = [e for e in reversed(logs)
                      if e.get("kind") in {"blocker", "question"}]
        decisions = [e for e in reversed(logs)
                     if e.get("kind") == "decision"]

        candidates: list[tuple[str, str]] = []
        candidates += [("Pinned memories", f"- ({m.kind}) {m.text}")
                       for m in pinned]
        candidates += [("Memories", f"- ({m.kind}) {m.text}") for m in rest]
        candidates += [("Open questions / blockers",
                        f"- **{e['kind']}**: {e['text']}") for e in open_items]
        candidates += [("Key decisions", f"- {e['text']}") for e in decisions]

        lines = ["# Memento — context pack"]
        used = estimate_tokens(lines[0])
        # Reserve room for the "omitted" note when not everything fits,
        # so the pack never silently drops items.
        total = used + sum(estimate_tokens("\n" + line)
                           for _, line in candidates)
        item_budget = budget_tokens - 16 if total > budget_tokens \
            else budget_tokens
        shown_sections: set[str] = set()
        omitted = 0
        for section, line in candidates:
            extra = []
            if section not in shown_sections:
                extra = ["", f"## {section}"]
            cost = sum(estimate_tokens("\n" + x) for x in extra + [line])
            if used + cost > item_budget:
                omitted += 1
                continue
            lines += extra + [line]
            shown_sections.add(section)
            used += cost
        if omitted:
            note = (f"_Omitted {omitted} item(s) to fit the "
                    f"~{budget_tokens}-token budget._")
            if used + estimate_tokens("\n\n" + note) <= budget_tokens:
                lines += ["", note]
        return "\n".join(lines)

    def status(self) -> dict:
        return {"root": str(self.root.resolve()),
                "dir": str(self.dir),
                "initialized": self.exists,
                "memories": len(self.all_memories()),
                "log_entries": len(self.all_logs())}
