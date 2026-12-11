# Contributing to agent-memento

Thanks for helping! This project stays small on purpose. Good contributions
make the core simpler, clearer, or easier to audit — not bigger.

## Quick start for contributors

```sh
git clone https://github.com/ChangsikYun/agent-memento.git
cd agent-memento
python -m unittest discover -s tests -v
python examples/mini_agent.py
```

No dependencies to install. Python 3.9+ is enough.

## What to work on

- Better recall ranking with a clear, testable explanation
- New exporters (for example, a one-page HTML checkpoint)
- Docs and translations, especially a friendly first-run guide
- Bug reports with a minimal reproduction in plain text

## What we avoid

- New required dependencies for the core
- Network calls or API keys in the core path
- Opaque scoring: if recall changes, explain why in the test and the docs

## Pull requests

1. Keep the change small and focused.
2. Add or update a test in `tests/`.
3. Update `README.md` if behaviour or commands change.
4. Run `python -m unittest discover -s tests -v` before you push.

Be kind in reviews. The goal is a tool people trust with their work.
