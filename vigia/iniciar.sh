#!/bin/sh
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/pronto ]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
  touch .venv/pronto
fi
exec .venv/bin/python app.py
