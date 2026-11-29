#!/usr/bin/env bash
# Single local/CI gate. Never publishes, deploys, or submits real credentials.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
EXPECTED="${1:?Supply the exact reviewed candidate SHA}"
test "$(git rev-parse HEAD)" = "$EXPECTED"
test -z "$(git status --porcelain)"
bash scripts/check_local.sh
echo "CHECK: default Worker bundle (dry-run only)"
(cd worker && npx --no-install wrangler deploy --dry-run --outdir ./dist/default)
echo "CHECK: secret ignore rules"
git check-ignore worker/.dev.vars worker/.dev.vars.local worker/.env.local
git ls-files --error-unmatch worker/.dev.vars.example >/dev/null
test -z "$(git status --porcelain)"
VERSION="$(python3 -c 'import json; print(json.load(open("custom_components/stellantis_vehicles/manifest.json"))["version"])')"
python3 scripts/build_release_zip.py --release-tag "$VERSION" --expected-commit "$EXPECTED"
unzip -tq dist/stellantis_vehicles.zip
python3 - <<'PY'
import hashlib, pathlib
p = pathlib.Path("dist/stellantis_vehicles.zip")
print("ZIP SHA-256:", hashlib.sha256(p.read_bytes()).hexdigest())
PY
echo "RC2 OFFLINE ACCEPTANCE: PASS"
echo "No deployment, release publication, real login or Free acceptance."
