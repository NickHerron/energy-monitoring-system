#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -x .venv/bin/python ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi

if [[ ! -d frontend/node_modules ]]; then
  (cd frontend && npm install)
fi

(cd backend && ../.venv/bin/python -m app.seed)
(cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
API_PID=$!
(cd frontend && npm run dev -- --host 127.0.0.1 --port 5173) &
WEB_PID=$!

trap 'kill $API_PID $WEB_PID' EXIT
echo "API: http://127.0.0.1:8000"
echo "Energy desk: http://127.0.0.1:5173"
wait
