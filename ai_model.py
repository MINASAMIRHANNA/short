#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import os
import pickle
import time
from importlib.util import find_spec
from dataclasses import dataclass
from datetime import datetime
from datetime import timezone
from typing import Any

import joblib


FEATURE_KEYS_DEFAULT = [
    "score",
    "trigger_price",
    "direction_is_long",
    "symbol_bucket",
    "spread_bps",
    "recent_pump_pct",
    "entry_distance_pct",
    "vol_ratio_watch",
    "vol_ratio_entry",
    "ret_1m_pct",
    "ret_3m_pct",
    "ret_5m_pct",
    "rsi",
    "rsi_slope",
    "bb_pct_b",
    "price_pos",
    "funding_rate",
    "oi_change_pct",
    "price_change_pct_24h",
    "atr_proxy_pct",
    "btc_ret_1m_pct",
]

_LIGHTGBM_FALLBACK_LOGGED = False


def lightgbm_available() -> bool:
    try:
        return find_spec("lightgbm") is not None
    except Exception:
        return False


def clamp01(x: float) -> float:
    return max(0.0, min(1.0, x))


def utc_ms() -> int:
    return int(time.time() * 1000)


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
        if math.isnan(v) or math.isinf(v):
            return default
        return v
    except Exception:
        return default


def vectorize(features: dict[str, Any], feature_keys: list[str]) -> list[float]:
    return [_safe_float(features.get(k, 0.0), 0.0) for k in feature_keys]


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _manual_auc(y_true: list[int], y_prob: list[float]) -> float:
    pos = [p for p, y in zip(y_prob, y_true) if y == 1]
    neg = [p for p, y in zip(y_prob, y_true) if y == 0]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    total = float(len(pos) * len(neg))
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / total if total > 0 else 0.5


def _precision_recall_accuracy(y_true: list[int], y_prob: list[float], threshold: float) -> tuple[float, float, float]:
    tp = fp = tn = fn = 0
    for y, p in zip(y_true, y_prob):
        pred = 1 if p >= threshold else 0
        if pred == 1 and y == 1:
            tp += 1
        elif pred == 1 and y == 0:
            fp += 1
        elif pred == 0 and y == 0:
            tn += 1
        else:
            fn += 1
    precision = float(tp) / float(tp + fp) if (tp + fp) > 0 else 0.0
    recall = float(tp) / float(tp + fn) if (tp + fn) > 0 else 0.0
    accuracy = float(tp + tn) / float(tp + tn + fp + fn) if (tp + tn + fp + fn) > 0 else 0.0
    return precision, recall, accuracy


def _logloss(y_true: list[int], y_prob: list[float]) -> float:
    if not y_true:
        return 0.0
    eps = 1e-12
    loss = 0.0
    for y, p in zip(y_true, y_prob):
        p = min(max(p, eps), 1.0 - eps)
        loss += -(y * math.log(p) + (1 - y) * math.log(1.0 - p))
    return loss / float(len(y_true))


def _brier(y_true: list[int], y_prob: list[float]) -> float:
    if not y_true:
        return 0.0
    acc = 0.0
    for y, p in zip(y_true, y_prob):
        diff = p - float(y)
        acc += diff * diff
    return acc / float(len(y_true))


def _split_time(rows: list[dict[str, Any]], frac_train: float = 0.8) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not rows:
        return [], []
    n_train = int(len(rows) * frac_train)
    n_train = max(1, min(len(rows) - 1, n_train)) if len(rows) > 1 else 1
    return rows[:n_train], rows[n_train:]


def _downsample_negatives(
    rows_sorted: list[dict[str, Any]],
    *,
    max_neg_to_pos_ratio: int,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    positives: list[dict[str, Any]] = []
    negatives: list[dict[str, Any]] = []
    for row in rows_sorted:
        label = int(row.get("label", 0))
        if label == 1:
            positives.append(row)
        else:
            negatives.append(row)

    raw_pos = len(positives)
    raw_neg = len(negatives)
    if raw_pos <= 0 or raw_neg <= 0:
        return rows_sorted, {
            "raw_samples": len(rows_sorted),
            "raw_pos_count": raw_pos,
            "raw_neg_count": raw_neg,
            "sampled_samples": len(rows_sorted),
            "sampled_pos_count": raw_pos,
            "sampled_neg_count": raw_neg,
        }

    ratio = max(1, int(max_neg_to_pos_ratio))
    max_neg = max(raw_pos * ratio, 1)
    if raw_neg <= max_neg:
        return rows_sorted, {
            "raw_samples": len(rows_sorted),
            "raw_pos_count": raw_pos,
            "raw_neg_count": raw_neg,
            "sampled_samples": len(rows_sorted),
            "sampled_pos_count": raw_pos,
            "sampled_neg_count": raw_neg,
        }

    sampled_negatives: list[dict[str, Any]] = []
    stride = float(raw_neg) / float(max_neg)
    idx = 0.0
    while len(sampled_negatives) < max_neg:
        pick = min(raw_neg - 1, int(idx))
        sampled_negatives.append(negatives[pick])
        idx += stride

    sampled_rows = positives + sampled_negatives
    sampled_rows.sort(key=lambda r: int(r.get("ts_ms", 0)))
    return sampled_rows, {
        "raw_samples": len(rows_sorted),
        "raw_pos_count": raw_pos,
        "raw_neg_count": raw_neg,
        "sampled_samples": len(sampled_rows),
        "sampled_pos_count": raw_pos,
        "sampled_neg_count": len(sampled_negatives),
    }


class ConstantProbModel:
    def __init__(self, p: float) -> None:
        self.p = clamp01(float(p))

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        return [[1.0 - self.p, self.p] for _ in x]


class NumpyLogisticModel:
    def __init__(
        self,
        weights: list[float],
        bias: float,
        means: list[float] | None = None,
        scales: list[float] | None = None,
    ) -> None:
        self.weights = list(weights)
        self.bias = float(bias)
        self.means = list(means or [])
        self.scales = list(scales or [])

    def _transform(self, row: list[float]) -> list[float]:
        if len(self.means) != len(row) or len(self.scales) != len(row):
            return row
        out: list[float] = []
        for value, mean, scale in zip(row, self.means, self.scales):
            denom = scale if abs(scale) > 1e-12 else 1.0
            out.append((value - mean) / denom)
        return out

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        out: list[list[float]] = []
        for row in x:
            transformed = self._transform(row)
            z = self.bias
            for w, v in zip(self.weights, transformed):
                z += w * v
            p = clamp01(_sigmoid(z))
            out.append([1.0 - p, p])
        return out


class LightGBMBoosterWrapper:
    def __init__(self, booster: Any) -> None:
        self.booster = booster

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        raw = self.booster.predict(x)
        out: list[list[float]] = []
        for value in list(raw):
            p = clamp01(_safe_float(value, 0.0))
            out.append([1.0 - p, p])
        return out


@dataclass
class ModelBundle:
    model: Any
    model_type: str
    model_version: str
    feature_keys: list[str]
    created_ts_ms: int
    metrics: dict[str, Any]


def _current_version() -> str:
    return datetime.now(timezone.utc).strftime("v%Y%m%d_%H%M%S")


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _atomic_write_json(path: str, payload: dict[str, Any]) -> None:
    _ensure_parent(path)
    temp = f"{path}.tmp-{os.getpid()}"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(payload, f, separators=(",", ":"), sort_keys=True)
    os.replace(temp, path)


def _atomic_write_model(path: str, payload: dict[str, Any]) -> None:
    _ensure_parent(path)
    temp = f"{path}.tmp-{os.getpid()}"
    joblib.dump(payload, temp)
    os.replace(temp, path)


def _read_version_payload(version_path: str) -> dict[str, Any] | None:
    if not os.path.exists(version_path):
        return None
    try:
        with open(version_path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        if isinstance(loaded, dict):
            return loaded
    except Exception:
        return None
    return None


def _find_latest_model_path(model_path: str) -> str | None:
    model_root = os.path.abspath(os.path.join(os.path.dirname(model_path), ".."))
    runs_dir = os.path.join(model_root, "runs")
    if not os.path.isdir(runs_dir):
        return None
    candidates: list[str] = []
    for name in os.listdir(runs_dir):
        path = os.path.join(runs_dir, name, "model.pkl")
        if os.path.isfile(path):
            candidates.append(path)
    if not candidates:
        return None
    candidates.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return candidates[0]


def load_model_bundle(model_path: str, version_path: str) -> ModelBundle | None:
    source_path = model_path if os.path.exists(model_path) else None
    version_payload = _read_version_payload(version_path)
    if source_path is None and isinstance(version_payload, dict):
        hinted_path = version_payload.get("path")
        if isinstance(hinted_path, str) and os.path.exists(hinted_path):
            source_path = hinted_path
    if source_path is None:
        source_path = _find_latest_model_path(model_path)
    if source_path is None:
        return None

    payload = None
    try:
        payload = joblib.load(source_path)
    except Exception:
        try:
            with open(source_path, "rb") as f:
                payload = pickle.load(f)
        except Exception:
            return None
    if not isinstance(payload, dict):
        return None

    model = payload.get("model")
    feature_keys = payload.get("feature_keys") or list(FEATURE_KEYS_DEFAULT)
    model_type = str(payload.get("model_type", "unknown"))
    model_version = str(payload.get("model_version", "unknown"))
    created_ts_ms = int(payload.get("created_ts_ms", utc_ms()))
    metrics = payload.get("metrics") or {}

    if isinstance(version_payload, dict):
        model_version = str(version_payload.get("model_version", model_version))

    return ModelBundle(
        model=model,
        model_type=model_type,
        model_version=model_version,
        feature_keys=list(feature_keys),
        created_ts_ms=created_ts_ms,
        metrics=dict(metrics),
    )


def predict_pump_prob(bundle: ModelBundle | None, features: dict[str, Any]) -> float:
    if bundle is None or bundle.model is None:
        return clamp01(_safe_float(features.get("score", 0.0), 0.0))

    x = [vectorize(features, bundle.feature_keys)]
    try:
        model = bundle.model
        if hasattr(model, "predict_proba"):
            proba = model.predict_proba(x)
            if proba and len(proba[0]) >= 2:
                return clamp01(_safe_float(proba[0][1], 0.0))
            return clamp01(_safe_float(proba[0][0], 0.0))
        if hasattr(model, "decision_function"):
            z = model.decision_function(x)
            if isinstance(z, (list, tuple)):
                z = z[0]
            return clamp01(_sigmoid(_safe_float(z, 0.0)))
    except Exception:
        pass
    return clamp01(_safe_float(features.get("score", 0.0), 0.0))


def _fit_with_sklearn(x_train: list[list[float]], y_train: list[int]) -> tuple[Any, str]:
    from sklearn.linear_model import LogisticRegression  # type: ignore

    clf = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)
    clf.fit(x_train, y_train)
    return clf, "logistic_regression"


def _fit_with_lightgbm(x_train: list[list[float]], y_train: list[int]) -> tuple[Any, str]:
    import lightgbm as lgb  # type: ignore
    import numpy as np

    x_arr = np.asarray(x_train, dtype=float)
    y_arr = np.asarray([1 if int(y) == 1 else 0 for y in y_train], dtype=int)
    pos = int(y_arr.sum())
    neg = max(0, int(len(y_arr) - pos))
    scale_pos_weight = min(50.0, max(1.0, float(neg) / float(max(1, pos))))
    clf = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        min_data_in_leaf=max(5, min(25, max(1, pos))),
        feature_fraction=0.9,
        bagging_fraction=0.8,
        bagging_freq=1,
        reg_lambda=1.0,
        reg_alpha=0.1,
        scale_pos_weight=scale_pos_weight,
        n_jobs=1,
        random_state=42,
    )
    fit_ok = False
    if len(x_arr) > 20 and len(set(y_arr.tolist())) > 1:
        try:
            n_val = max(10, int(len(x_arr) * 0.2))
            n_val = min(max(1, n_val), len(x_arr) - 1)
            x_fit = x_arr[:-n_val]
            y_fit = y_arr[:-n_val]
            x_val = x_arr[-n_val:]
            y_val = y_arr[-n_val:]
            if len(set(y_val.tolist())) > 1:
                callbacks = [lgb.early_stopping(stopping_rounds=25, verbose=False)]
                clf.fit(
                    x_fit,
                    y_fit,
                    eval_set=[(x_val, y_val)],
                    eval_metric="auc",
                    callbacks=callbacks,
                )
            else:
                clf.fit(x_arr, y_arr)
            fit_ok = True
        except TypeError as exc:
            if "force_all_finite" not in str(exc):
                raise
        except Exception:
            raise

    if not fit_ok:
        try:
            clf.fit(x_arr, y_arr)
            fit_ok = True
        except TypeError as exc:
            if "force_all_finite" not in str(exc):
                raise

    if fit_ok:
        return clf, "lightgbm"

    train_set = lgb.Dataset(x_arr, label=y_arr)
    params = {
        "objective": "binary",
        "learning_rate": 0.05,
        "num_leaves": 31,
        "min_data_in_leaf": max(5, min(25, max(1, pos))),
        "feature_fraction": 0.9,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l1": 0.1,
        "lambda_l2": 1.0,
        "scale_pos_weight": scale_pos_weight,
        "verbosity": -1,
        "seed": 42,
        "num_threads": 1,
    }
    booster = lgb.train(params, train_set, num_boost_round=200)
    return LightGBMBoosterWrapper(booster), "lightgbm"


def _fit_with_numpy(x_train: list[list[float]], y_train: list[int]) -> tuple[Any, str]:
    x: list[list[float]] = []
    for row in x_train:
        x.append([_safe_float(v, 0.0) for v in row])
    y = [1 if int(v) == 1 else 0 for v in y_train]

    if not x:
        model = NumpyLogisticModel(weights=[0.0], bias=0.0, means=[0.0], scales=[1.0])
        return model, "numpy_logistic_regression"

    n_features = len(x[0])
    n_samples = len(x)
    if n_samples > 20_000:
        step = max(1, n_samples // 20_000)
        x = x[::step]
        y = y[::step]
        n_samples = len(x)

    means = [0.0] * n_features
    for row in x:
        for idx, value in enumerate(row):
            means[idx] += value
    means = [value / float(n_samples) for value in means]

    variances = [0.0] * n_features
    for row in x:
        for idx, value in enumerate(row):
            diff = value - means[idx]
            variances[idx] += diff * diff
    scales = [math.sqrt(v / float(n_samples)) if v > 0 else 1.0 for v in variances]
    scales = [s if s > 1e-8 else 1.0 for s in scales]

    x_norm: list[list[float]] = []
    for row in x:
        x_norm.append([(value - means[idx]) / scales[idx] for idx, value in enumerate(row)])

    w = [0.0] * n_features
    b = 0.0
    lr = 0.02
    reg = 1e-3
    epochs = 250

    for _ in range(epochs):
        grad_w = [0.0] * n_features
        grad_b = 0.0
        for row, target in zip(x_norm, y):
            z = b
            for idx, value in enumerate(row):
                z += w[idx] * value
            z = max(-30.0, min(30.0, z))
            p = _sigmoid(z)
            err = p - float(target)
            grad_b += err
            for idx, value in enumerate(row):
                grad_w[idx] += err * value

        inv_n = 1.0 / float(n_samples)
        grad_b = max(-5.0, min(5.0, grad_b * inv_n))
        for idx in range(n_features):
            gw = grad_w[idx] * inv_n + reg * w[idx]
            gw = max(-5.0, min(5.0, gw))
            w[idx] -= lr * gw
        b -= lr * grad_b

        if not math.isfinite(b):
            b = 0.0
        for idx, value in enumerate(w):
            if not math.isfinite(value):
                w[idx] = 0.0

    model = NumpyLogisticModel(
        weights=[float(v) for v in w],
        bias=float(b),
        means=[float(v) for v in means],
        scales=[float(v) for v in scales],
    )
    return model, "numpy_logistic_regression"


def _metrics(y_true: list[int], y_prob: list[float], threshold: float) -> dict[str, Any]:
    auc = _manual_auc(y_true, y_prob)
    precision, recall, accuracy = _precision_recall_accuracy(y_true, y_prob, threshold)
    return {
        "auc": float(auc),
        "logloss": float(_logloss(y_true, y_prob)),
        "brier": float(_brier(y_true, y_prob)),
        "precision_at_min_prob": float(precision),
        "recall_at_min_prob": float(recall),
        "accuracy_at_min_prob": float(accuracy),
        "samples": int(len(y_true)),
        "pos_rate": float(sum(y_true) / float(len(y_true) or 1)),
    }


def train_and_save_model(
    *,
    rows: list[dict[str, Any]],
    min_prob_threshold: float,
    model_path: str,
    version_path: str,
    max_neg_to_pos_ratio: int = 20,
    extra_metrics: dict[str, Any] | None = None,
) -> ModelBundle:
    global _LIGHTGBM_FALLBACK_LOGGED
    feature_keys = list(FEATURE_KEYS_DEFAULT)
    lightgbm_ok = lightgbm_available()
    rows_sorted = sorted(rows, key=lambda r: int(r.get("ts_ms", 0)))
    sampled_rows, sample_meta = _downsample_negatives(
        rows_sorted,
        max_neg_to_pos_ratio=max_neg_to_pos_ratio,
    )
    model_version = _current_version()
    created_ts = utc_ms()

    train_rows, val_rows = _split_time(sampled_rows, 0.8)
    if not val_rows:
        val_rows = train_rows

    x_train = [vectorize(r.get("features", {}), feature_keys) for r in train_rows]
    y_train = [int(r.get("label", 0)) for r in train_rows]
    x_val = [vectorize(r.get("features", {}), feature_keys) for r in val_rows]
    y_val = [int(r.get("label", 0)) for r in val_rows]

    model: Any = None
    model_type = "unknown"
    model_select_reason = "unknown"
    fit_errors: list[str] = []

    if len(set(y_train)) < 2:
        pos_rate = sum(y_train) / float(len(y_train) or 1)
        model = ConstantProbModel(pos_rate if y_train else 0.5)
        model_type = "constant"
        model_select_reason = "single_class_training_data"
    else:
        if lightgbm_ok:
            try:
                model, model_type = _fit_with_lightgbm(x_train, y_train)
                model_select_reason = "lightgbm_available"
            except Exception as exc:
                fit_errors.append(f"lightgbm:{exc}")
                model_select_reason = "lightgbm_fit_failed_using_numpy_fallback"
        else:
            if not _LIGHTGBM_FALLBACK_LOGGED:
                print("[ai_gatekeeper] lightgbm unavailable; using logistic_regression", flush=True)
                _LIGHTGBM_FALLBACK_LOGGED = True
            try:
                model, model_type = _fit_with_sklearn(x_train, y_train)
                model_select_reason = "lightgbm_import_unavailable_using_logreg_fallback"
            except Exception as exc:
                fit_errors.append(f"sklearn:{exc}")
        if model is None:
            try:
                model, model_type = _fit_with_numpy(x_train, y_train)
                if model_select_reason == "unknown":
                    model_select_reason = "numpy_fallback"
            except Exception as exc:
                fit_errors.append(f"numpy:{exc}")
        if model is None:
            pos_rate = sum(y_train) / float(len(y_train) or 1)
            model = ConstantProbModel(pos_rate)
            model_type = "constant"
            model_select_reason = "all_fitters_failed_constant_fallback"

    print(
        f"[ai_gatekeeper] model_type_selected={model_type} reason={model_select_reason}",
        flush=True,
    )

    probs = []
    temp_bundle = ModelBundle(model, model_type, model_version, feature_keys, created_ts, {})
    for row in val_rows:
        probs.append(predict_pump_prob(temp_bundle, row.get("features", {})))

    metrics = _metrics(y_val, probs, min_prob_threshold)
    metrics["train_samples"] = len(train_rows)
    metrics["val_samples"] = len(val_rows)
    metrics["max_neg_to_pos_ratio"] = int(max(1, max_neg_to_pos_ratio))
    metrics["lightgbm_ok"] = bool(lightgbm_ok)
    metrics["lightgbm_selected"] = bool(model_type == "lightgbm")
    metrics["model_type_selected"] = model_type
    metrics["model_type_reason"] = model_select_reason
    metrics.update(sample_meta)
    if extra_metrics:
        metrics.update(dict(extra_metrics))
    if fit_errors:
        metrics["fit_errors"] = fit_errors

    return _save_bundle(
        model=model,
        model_type=model_type,
        model_version=model_version,
        feature_keys=feature_keys,
        created_ts_ms=created_ts,
        metrics=metrics,
        model_path=model_path,
        version_path=version_path,
    )


def _save_bundle(
    *,
    model: Any,
    model_type: str,
    model_version: str,
    feature_keys: list[str],
    created_ts_ms: int,
    metrics: dict[str, Any],
    model_path: str,
    version_path: str,
) -> ModelBundle:
    bundle = ModelBundle(
        model=model,
        model_type=model_type,
        model_version=model_version,
        feature_keys=list(feature_keys),
        created_ts_ms=created_ts_ms,
        metrics=dict(metrics),
    )

    model_root = os.path.abspath(os.path.join(os.path.dirname(model_path), ".."))
    runs_dir = os.path.join(model_root, "runs")
    artifact_dir = os.path.join(runs_dir, model_version)
    os.makedirs(artifact_dir, exist_ok=True)

    artifact_model_path = os.path.join(artifact_dir, "model.pkl")
    artifact_meta_path = os.path.join(artifact_dir, "meta.json")

    payload = {
        "model": bundle.model,
        "model_type": bundle.model_type,
        "model_version": bundle.model_version,
        "feature_keys": bundle.feature_keys,
        "created_ts_ms": bundle.created_ts_ms,
        "metrics": bundle.metrics,
    }
    _atomic_write_model(artifact_model_path, payload)

    version_payload = {
        "model_version": bundle.model_version,
        "created_ts_ms": bundle.created_ts_ms,
        "metrics": bundle.metrics,
        "path": artifact_model_path,
    }
    _atomic_write_json(artifact_meta_path, version_payload)

    # Update current atomically.
    _atomic_write_model(model_path, payload)
    _atomic_write_json(version_path, version_payload)

    return bundle
