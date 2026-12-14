#!/usr/bin/env bash
# Each Vercel service builds in its own checkout. Generate from committed inputs,
# never from a developer's ignored runtime/public directories.
set -euo pipefail
service="${1:?Choose frontend or backend}"
case "$service" in frontend|backend) ;; *) exit 2 ;; esac
cd "$(dirname "$0")/../.."
mkdir -p .migration-cache
python3 - <<'PY'
import fcntl, os, subprocess
with open(".migration-cache/npm_migration.lock", "w") as lock:
    fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
    if not os.path.exists("scripts/migration/node_modules/.package-lock.json"):
        subprocess.run(["npm", "ci", "--prefix", "scripts/migration", "--no-audit", "--no-fund"], check=True)
PY
python3 -m pip install --disable-pip-version-check --target ".migration-cache/python-$service" -r apps/backend/requirements.txt
export PYTHONPATH="$PWD/.migration-cache/python-$service${PYTHONPATH:+:$PYTHONPATH}"
python3 scripts/migration/prepare_release.py --service "$service"
node scripts/migration/check_release.mjs "$service"
if [ "$service" = frontend ]; then
  npm run build --prefix apps/web
fi
