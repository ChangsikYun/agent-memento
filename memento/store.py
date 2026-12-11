"""Local-first memory store for AI agents.

Everything is plain text on purpose:
- ``memories.jsonl`` — one JSON object per line, easy to diff and grep
- ``log.jsonl`` — decisions, progress, blockers and open questions
- ``checkpoint.md`` / ``context.md`` — human-readable summaries

No database, no network, no API key needed for the core.
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9가-힣]+", text.lower()))


@dataclass
class Memory:
    id: str
    text: str
    kind: str = "fact"
    tags: list[str] = field(default_factory=list)
    importance: int = 3
    created_at: str = field(default_factory=_now)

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
                 tags: list[str] | None = None, importance: int = 3) -> Memory:
        text = text.strip()
        if not text:
            raise ValueError("memory text must not be empty")
        if kind not in {"fact", "decision", "preference", "gotcha", "goal"}:
            raise ValueError(f"unknown kind: {kind}")
        mem = Memory(id=uuid.uuid4().hex[:12], text=text, kind=kind,
                     tags=tags or [], importance=max(1, min(5, importance)))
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
            # overlap matters most, then importance, then recency
            score = overlap * 10 + mem.importance + idx * 0.01
            scored.append((score, idx, mem))
        scored.sort(key=lambda t: t[0], reverse=True)
        return [m for _, _, m in scored[:limit]]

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

    def context_pack(self, query: str = "", limit: int = 8) -> str:
        """Build the compact pack to paste into the next agent session."""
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

    def status(self) -> dict:
        return {"root": str(self.root.resolve()),
                "dir": str(self.dir),
                "initialized": self.exists,
                "memories": len(self.all_memories()),
                "log_entries": len(self.all_logs())}
