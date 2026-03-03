#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

python scripts/env_audit.py --compose docker-compose.yml --out docs/env

python - <<'PY'
import json
from pathlib import Path

manifest = json.loads(Path('docs/env/manifest.json').read_text(encoding='utf-8'))
services = manifest.get('services', {})
summary = manifest.get('summary', {})

missing_required = []
for svc_name, svc in services.items():
    for var, spec in svc.get('vars', {}).items():
        if spec.get('from_code') == 'unknown':
            continue
        if spec.get('required'):
            if not spec.get('from_compose'):
                missing_required.append((svc_name, var))

required = int(summary.get('required', 0))
optional = int(summary.get('optional', 0))
secrets = int(summary.get('secrets', 0))
unused = int(summary.get('unused', 0))
missing = int(summary.get('missing', 0))
conflicts = int(summary.get('conflicts', 0))

print(
    "env_validate summary "
    f"required={required} optional={optional} secrets={secrets} "
    f"missing={missing} unused={unused} conflicts={conflicts}"
)

if missing_required:
    print('missing required vars for enabled services:')
    for svc, var in sorted(missing_required):
        print(f"- {svc}: {var}")
    raise SystemExit(1)
PY
