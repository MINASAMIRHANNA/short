#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "[smoke_lightgbm] building ai_gatekeeper"
docker compose build ai_gatekeeper

echo "[smoke_lightgbm] starting redis + ai_gatekeeper"
docker compose up -d redis ai_gatekeeper

echo "[smoke_lightgbm] import check"
docker compose exec -T ai_gatekeeper python -c "import lightgbm as lgb; print('lightgbm', lgb.__version__)"

echo "[smoke_lightgbm] tiny train check"
docker compose exec -T ai_gatekeeper python - <<'PY'
import lightgbm as lgb
import numpy as np

rng = np.random.default_rng(7)
X = rng.normal(size=(200, 5))
y = (rng.random(200) > 0.7).astype(int)
d = lgb.Dataset(X, label=y)
m = lgb.train(
    {
        'objective': 'binary',
        'verbosity': -1,
        'num_leaves': 15,
        'learning_rate': 0.1,
        'num_threads': 1,
    },
    d,
    num_boost_round=10,
)
print('train_ok', True, 'best_iter', m.current_iteration())
PY

echo "[smoke_lightgbm] log scan"
if docker compose logs --tail=200 ai_gatekeeper | grep -q "No module named 'lightgbm'"; then
  echo "[smoke_lightgbm] FAIL: found lightgbm import error in ai_gatekeeper logs"
  exit 1
fi

echo "[smoke_lightgbm] PASS"
