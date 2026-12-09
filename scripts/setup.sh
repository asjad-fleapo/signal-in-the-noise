#!/bin/sh
# One-time local setup: Node deps (root + apps/web), a Python venv for the API, and .env files.
set -eu
cd "$(dirname "$0")/.."

npm install

if [ ! -x apps/api/.venv/bin/python ]; then
  python3.12 -m venv apps/api/.venv
fi
if command -v uv >/dev/null 2>&1; then
  uv pip install --python apps/api/.venv/bin/python -r apps/api/requirements-dev.txt
else
  apps/api/.venv/bin/python -m pip install -r apps/api/requirements-dev.txt
fi

for app in api web; do
  if [ ! -f "apps/$app/.env" ]; then
    cp "apps/$app/.env.example" "apps/$app/.env"
    echo "created apps/$app/.env from .env.example"
  fi
done

echo "Setup done. Run: npm run dev"
