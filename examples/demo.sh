#!/bin/sh
# 60-second demo. Run from the repo root.
set -e
PY=python3
REPO_ROOT=$(pwd)
export PYTHONPATH="$REPO_ROOT${PYTHONPATH:+:$PYTHONPATH}"
rm -rf /tmp/memento-demo
mkdir -p /tmp/memento-demo
cd /tmp/memento-demo
$PY -m memento init
$PY -m memento remember "Deploy with npm run deploy, never npm publish" --kind gotcha --tag deploy --importance 5
$PY -m memento remember "The user prefers short answers in Korean" --kind preference
$PY -m memento log "Chose local Markdown storage so history stays git-diffable" --kind decision
$PY -m memento recall "deploy"
$PY -m memento checkpoint --title "Demo checkpoint"
$PY -m memento resume
echo ""
echo "Done. Look at .memento/checkpoint.md — it is plain Markdown you can commit."
