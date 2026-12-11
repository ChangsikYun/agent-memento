"""Mini agent demo — no API key needed.

This is a pretend agent that shows the point of memento:
session 1 learns something, session 2 (a fresh process) remembers it
without being told twice.

Run:
    python examples/mini_agent.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memento.store import MementoStore


def session_1(store: MementoStore) -> None:
    print("--- Session 1: learning ---")
    store.remember("Deploy with `npm run deploy`, never `npm publish`",
                   kind="gotcha", tags=["deploy"], importance=5)
    store.remember("The user prefers short answers in Korean", kind="preference")
    store.log("Chose local Markdown storage so history stays git-diffable",
              kind="decision")
    store.log("Deploy gotcha saved", kind="progress")
    store.checkpoint(title="Session 1 checkpoint")
    print("Saved a deploy gotcha and a preference. Imagine this process exits now.\n")


def session_2(store: MementoStore) -> None:
    print("--- Session 2: a fresh process, same folder ---")
    print("User asks: 'How do I deploy?'")
    for mem in store.recall("deploy"):
        print(f"  Recalled ({mem.kind}): {mem.text}")
    print("\nThe agent did not ask the user again. That is the whole idea.\n")


if __name__ == "__main__":
    demo_dir = Path(__file__).resolve().parent / ".demo-project"
    demo_dir.mkdir(exist_ok=True)
    store = MementoStore(demo_dir)
    session_1(store)
    # Simulate a restart: make a brand-new store object on the same folder.
    session_2(MementoStore(demo_dir))
