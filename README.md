# agent-memento

**Local-first memory and checkpoints for AI agents.**

> Your agent remembers. You can audit it. Anyone can resume it.

No database. No cloud. No API key. Just plain Markdown and JSONL files
your agent — and you — can read, diff, and commit with git.

한국어 안내: [README.ko.md](README.ko.md)

---

## The problem

AI agents are useful for an hour and amnesiac the next morning.

- You tell an agent your deploy rule, your preferences, and a decision you
  made together. Next session, it asks you all over again.
- Long work disappears into a chat log you cannot grep, diff, or resume.
- When an agent makes a mistake, you cannot see *what it remembered* and
  *why it acted that way*.

Most agent memory tools solve this with a hosted vector database, an API
key, and a new framework to learn. That is too much for a weekend project
and too opaque for work you need to trust.

## The idea

`agent-memento` is deliberately tiny:

1. **Remember in plain text.** Facts, decisions, preferences, and gotchas
   go into `.memento/memories.jsonl` — one JSON object per line.
2. **Log what happened.** Decisions, progress, blockers, and open questions
   go into `.memento/log.jsonl`.
3. **Checkpoint in Markdown.** One command writes a human-readable
   `.memento/checkpoint.md` with goals, decisions, done work, and open
   questions.
4. **Resume by pasting.** The next session runs `memento resume` and gets a
   compact context pack. No magic, no hidden state.

If you can read Markdown, you can audit your agent's memory.

## Why this can become popular

Honestly, not every repo becomes popular. This one has a real chance
because it is built around five things popular tools share:

1. **It solves a pain everyone feels, every day.** Every agent user has
   re-explained the same rule twice. Memory loss is not an edge case.
2. **It works in 60 seconds.** `pip install` is not even required for the
   demo — clone, run one Python file, and you see a second session
   remember what the first one learned.
3. **It has zero required dependencies.** Python 3.9+ standard library
   only. Nothing to install, break, or pay for. That is why people try it.
4. **It is vendor-neutral.** It works with Claude Code, Codex, Copilot,
   Cursor, or a script you wrote yourself, because it is just files and a
   CLI. No lock-in means more people can adopt it.
5. **It is auditable by design.** Recall is keyword + importance +
   recency, explained in the code and the docs. When memory matters,
   explainability beats cleverness. People share tools they can trust.

The goal is not to be the biggest agent framework. It is to be the
smallest tool people reach for first — the `git log` for agent work.

---

## 60-second quickstart

You need Python 3.9 or newer. Nothing else.

```sh
git clone https://github.com/ChangsikYun/agent-memento.git
cd agent-memento

# See it work with no API key:
python examples/mini_agent.py

# Or try the CLI in a fresh folder:
mkdir /tmp/my-project && cd /tmp/my-project
python -m memento init
python -m memento remember "Deploy with npm run deploy, never npm publish" --kind gotcha --tag deploy --importance 5
python -m memento recall "deploy"
python -m memento checkpoint --title "End of day"
python -m memento resume
```

Or run the scripted demo:

```sh
sh examples/demo.sh
```

Install as a command (optional):

```sh
pip install .
memento status
```

---

## Usage — the friendly guide

Think of memento as a notebook your agent keeps for you. There are only
a few commands to learn, and each one does one thing.

### 1. Start a project: `init`

Run this once in your project folder. It creates a `.memento/` folder.

```sh
python -m memento init
```

You will get:

```text
.memento/
  memories.jsonl   # everything you asked it to remember
  log.jsonl        # decisions, progress, blockers, questions
  checkpoint.md    # human-readable summary
  context.md       # the pack you paste into the next session
  checkpoint.html  # shareable one-page export (after `memento export`)
```

Commit `.memento/` with git if you want shared memory. Add it to
`.gitignore` if the memory is only for you.

### 2. Remember something: `remember`

Save a fact, a decision, a preference, a gotcha, or a goal.

```sh
# A rule the agent must not forget:
python -m memento remember "Deploy with npm run deploy, never npm publish" --kind gotcha --tag deploy --importance 5

# A preference:
python -m memento remember "The user prefers short answers in Korean" --kind preference

# A goal:
python -m memento remember "Ship the marathon tracker by June" --kind goal

# A plain fact (the default kind):
python -m memento remember "This project uses Python 3.12"
```

Kinds: `fact`, `decision`, `preference`, `gotcha`, `goal`.
Importance: `1` (nice to know) to `5` (never forget). Default is `3`.
Tags are optional and repeatable: `--tag deploy --tag release`.

**Tip:** save gotchas the moment you learn them. The best memory is
written when the pain is fresh, not at the end of the week.

### 3. Recall it later: `recall`

```sh
python -m memento recall "deploy"
# - (gotcha) Deploy with npm run deploy, never npm publish [deploy]  (id: a9c2cb6704f2)

python -m memento recall "Korean" --limit 3
```

How recall works — no black box:

- It looks for word overlap between your query and the memory text, tags,
  and kind.
- It ranks by overlap first, then importance, then recency.
- If nothing matches, it says so instead of inventing an answer.

That simplicity is a feature. You can explain every result.

### 4. Log what happened: `log`

A memory is *what to know*. A log is *what happened*.

```sh
python -m memento log "Chose Postgres over SQLite for concurrent writes" --kind decision
python -m memento log "Auth flow works end to end" --kind progress
python -m memento log "Waiting on the designer's logo file" --kind blocker
python -m memento log "Should the tracker support offline mode?" --kind question
```

Kinds: `decision`, `progress`, `blocker`, `question`.

### 5. Checkpoint and resume: `checkpoint` / `resume`

At the end of a work session, save a checkpoint:

```sh
python -m memento checkpoint --title "End of day — auth done"
```

This writes `.memento/checkpoint.md` and `.memento/context.md` with:

- Goals
- Key decisions
- What is done
- Open questions / blockers
- All memories

In a new session — a new chat, a new computer, a new teammate — run:

```sh
python -m memento resume
```

Copy the output and paste it into the agent's first message. That is the
whole handoff. You can also run `python -m memento resume "deploy"` to
recall memories about one topic.

When the next session has a tight context window, cap the pack:

```sh
python -m memento resume --budget 800
```

The pack then stays within about 800 tokens (a rough four-characters-
per-token estimate), filling in priority order: pinned memories first,
then recalled/top memories, open blockers/questions, and recent
decisions. Anything left out is counted in a note at the end, never
dropped silently. Pin a memory that must never fade with
`remember "..." --pin`: pinned memories do not decay and rank first.
Unpinned memories decay gently — their importance halves every 90 days
— so fresh knowledge gradually outranks stale knowledge in `recall`.

Check how you are doing any time:

```sh
python -m memento status
```

### 6. Forget a memory — safely: `forget`

Memories go stale. A deploy rule changes, a preference flips, a gotcha
no longer applies. Delete it by id — the id is shown when you `recall`:

```sh
python -m memento recall "deploy"
# - (gotcha) Deploy with npm run deploy, never npm publish [deploy]  (id: a9c2cb6704f2)

python -m memento forget a9c2cb6704f2
# Delete [gotcha] Deploy with npm run deploy, never npm publish? [y/N]
```

A unique prefix of the id is enough, and `--yes` skips the prompt for
scripts:

```sh
python -m memento forget a9c2cb6704f2 --yes
```

Forgetting is explicit and audited: the memory itself is removed, but a
log entry is kept — "Forgot memory `<id>`: `<text>`" — so the history
still shows that something was forgotten, and when. Nothing is deleted
silently.

In Python:

```python
removed = store.forget("a9c2cb6704f2")  # returns the deleted Memory, or None
```

### 7. Share a checkpoint as one HTML page: `export`

Markdown is great for developers. For a teammate, a manager, or a
future you on a phone, a single HTML file is easier:

```sh
python -m memento export --title "End of week — auth done"
# Wrote .memento/checkpoint.html — a single self-contained HTML file you can share.

python -m memento export --title "Sprint review" --output /tmp/review.html
```

The export regenerates the checkpoint first, so the HTML never goes
stale. It has no external assets and no JavaScript — just inline CSS
and your content, escaped safely. Send the file, open it in a browser,
done.

### 8. Connect to Claude Code / Claude Desktop: `serve` (MCP)

Copy-pasting `memento resume` output works, but an MCP host can call
memento as tools directly. `memento serve` starts a Model Context
Protocol server on stdio — standard library only, no network, no API
key — exposing five tools over the same `.memento/` files as the CLI:

| Tool | Does |
|---|---|
| `memento_remember(text, kind, tags, importance)` | Save a memory |
| `memento_recall(query, limit)` | Find memories |
| `memento_log(text, kind)` | Log a decision / progress / blocker / question |
| `memento_checkpoint(title)` | Write `checkpoint.md` + `context.md` |
| `memento_context_pack(query)` | Get the session-start context pack |

Add it to your MCP host config. For Claude Desktop
(`claude_desktop_config.json`) or a project `.mcp.json` for Claude
Code:

```json
{
  "mcpServers": {
    "memento": {
      "command": "python",
      "args": ["-m", "memento", "serve"],
      "cwd": "/path/to/your/project"
    }
  }
}
```

If you installed the package (`pip install .`), `"command": "memento",
"args": ["serve"]` works too. The server creates `.memento/` in the
working folder if it does not exist yet, and CLI and MCP sessions
share the same memory files — remember something in Claude, recall it
from the terminal.

---

## Use it from Python

The CLI is a thin wrapper. Use the same store in your own agent:

```python
from memento.store import MementoStore

store = MementoStore(".")  # looks for ./.memento/
store.remember(
    "Deploy with npm run deploy",
    kind="gotcha", tags=["deploy"], importance=5,
)
store.log("Chose local Markdown storage", kind="decision")

for mem in store.recall("deploy"):
    print(mem.kind, mem.text)

store.checkpoint(title="End of day")
print(store.context_pack())
```

A minimal agent loop looks like this:

```python
# 1. At the start: load context
context = store.context_pack()
prompt = context + "\n\nUser: " + user_message

# 2. During work: save what matters
store.log("Did X", kind="progress")
store.remember("Gotcha: Y", kind="gotcha")

# 3. At the end: checkpoint
store.checkpoint(title="Session summary")
```

See `examples/mini_agent.py` for a complete, runnable version with no
API key.

## Use it with any agent

If your agent host speaks MCP (Claude Code, Claude Desktop, and
others), connect `memento serve` as in section 8 above and the agent
gets remember/recall as native tools.

Otherwise, because memento is just files, you do not need a plugin.
Add this to your agent's instructions (for example, in `AGENTS.md`):

```text
Use agent-memento for memory in this repo:
- Before you start, run `python -m memento resume` and read the context.
- When you learn a rule, preference, or gotcha, save it with
  `python -m memento remember "..." --kind gotcha`.
- When you make a decision, log it with
  `python -m memento log "..." --kind decision`.
- When you finish, run `python -m memento checkpoint`.
```

That is it. The agent does not need to know how the store works inside.

---

## File layout

```text
agent-memento/
  README.md                  # you are here
  README.ko.md               # Korean quickstart
  LICENSE                    # MIT
  CONTRIBUTING.md
  pyproject.toml
  memento/
    __init__.py
    __main__.py              # `python -m memento`
    cli.py                   # the commands
    store.py                 # the store: remember / recall / log / checkpoint / forget / export
    mcp_server.py            # MCP server on stdio (`memento serve`)
  examples/
    mini_agent.py            # no-API-key demo of two sessions
    demo.sh                  # 60-second scripted demo
  tests/
    test_store.py            # run with: python -m unittest discover -s tests -v
    test_mcp.py              # MCP server tests, no network
```

## What this is not

- **Not a framework.** It will not plan, browse, or run tools for you.
  Pair it with the agent you already like.
- **Not a vector database.** Recall is keyword-based on purpose. If you
  need semantic search, add it as an optional layer — the files stay
  readable either way.
- **Not a cloud service.** Your memories stay in your folder unless you
  commit them. That is the point.

## Roadmap

- [x] `memento export` — one-page HTML checkpoint to share
- [x] `memento forget <id>` — safe, explicit deletion with a log entry
- [x] `memento serve` — MCP server so agent hosts call remember/recall natively
- [ ] Optional semantic recall (local embeddings, off by default)
- [ ] Multi-project `memento list` and shared team memory
- [x] Token-budgeted `resume --budget`, pinned memories, 90-day decay
- [ ] Better ranking with tests that explain every change

Ideas and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## FAQ

**Do I need an API key?**
No. The core is standard-library Python only.

**Where is my data?**
In `.memento/` inside your project. Delete the folder and the memory is
gone. Commit it and the memory travels with git.

**Can two people share one memory?**
Yes — commit `.memento/` and both of you run `memento resume`. Treat
checkpoints like you treat commit messages: short, honest, and frequent.

**What if recall returns nothing?**
That means no saved memory matched. Save the fact first with
`remember`, then try again. Memento never invents a memory.

**Is this production-ready?**
It is version 0.4.0: small, tested, and honest about its limits. Use it
for real projects, keep backups, and report bugs — that is how 0.3
becomes 1.0.

## Contributing

Small, clear contributions are the most welcome. Run the tests, add a
test for new behaviour, and update this README if commands change.

```sh
python -m unittest discover -s tests -v
python examples/mini_agent.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE). Made by
[Changsik Yun](https://github.com/ChangsikYun).
