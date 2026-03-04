#!/usr/bin/env python3
from __future__ import annotations

import asyncio
import argparse
import hashlib
import json
import os
import pickle
import re
import subprocess
import time
import uuid
from datetime import datetime
from datetime import timedelta
from datetime import timezone
from typing import Any

import httpx

from ai_model import ModelBundle
from ai_model import lightgbm_available
from ai_model import load_model_bundle
from ai_model import predict_pump_prob
from ai_model import train_and_save_model
from ai_store import PumpAIStore
from ai_store_diag import get_db_stats
from binance_rest import BinanceFuturesREST
from config import AIGatekeeperConfig
from config import load_ai_gatekeeper_config
from oi_provider import OpenInterestProvider
from redis_queue import RedisQueue
from signal_event import ArmWatchEventV1
from signal_event import build_arm_entry_event

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None  # type: ignore


def utc_ms() -> int:
    return int(time.time() * 1000)


def seconds_until_daily_hour(hour_utc: int) -> float:
    now = datetime.now(timezone.utc)
    target = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    if target <= now:
        target = target + timedelta(days=1)
    return max(5.0, (target - now).total_seconds())


def _hash_bucket(text: str, mod: int = 1000) -> int:
    if not text:
        return 0
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return int(digest[:12], 16) % mod


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def _to_rest_symbol(symbol: str) -> str:
    value = str(symbol or "").upper().strip()
    for suffix in ("-PERP.BINANCE", "-PERP"):
        if value.endswith(suffix):
            return value[: -len(suffix)]
    return value


SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,}USDT$")

ALIAS_CHAINS: dict[str, list[str]] = {
    "require_oi_on_arm": ["PUMP_REQUIRE_OI_ON_ARM", "REQUIRE_OI_ON_ARM"],
    "oi_enforce_stage": ["PUMP_OI_ENFORCE_STAGE", "OI_ENFORCE_STAGE"],
    "watch_score_threshold": ["GK_WATCH_SCORE_THRESHOLD", "WATCH_SCORE_MIN", "AI_WATCH_SCORE_MIN"],
    "prob_threshold": ["GK_PROB_THRESHOLD", "AI_MIN_PUMP_PROB_ARM"],
}


def _env_source(before: dict[str, str | None], key: str) -> str:
    if before.get(key) is not None:
        return "env"
    if os.getenv(key) is not None:
        return "dotenv"
    return "default"


def _warn_alias_conflicts() -> None:
    for name, chain in ALIAS_CHAINS.items():
        present = [(key, os.getenv(key)) for key in chain if os.getenv(key) is not None]
        if len(present) < 2:
            continue
        distinct = {str(v) for _, v in present}
        if len(distinct) <= 1:
            continue
        winner = present[0][0]
        details = ", ".join(f"{k}={v!r}" for k, v in present)
        print(
            f"[gk_cfg] alias_conflict group={name} values={details} winner={winner}",
            flush=True,
        )


def load_cfg() -> AIGatekeeperConfig:
    tracked_keys = {
        "AI_MIN_PUMP_PROB_ARM",
        "AI_WATCH_SCORE_MIN",
        "GK_PROB_THRESHOLD",
        "GK_WATCH_SCORE_THRESHOLD",
        "PUMP_OI_ENFORCE_STAGE",
        "OI_ENFORCE_STAGE",
        "PUMP_REQUIRE_OI_ON_ARM",
        "REQUIRE_OI_ON_ARM",
        "AI_BOOTSTRAP_MODE",
    }
    before = {key: os.getenv(key) for key in tracked_keys}
    dotenv_loaded = False
    for candidate in (".env", ".env.pump_hunter_futures"):
        if load_dotenv is None or not os.path.exists(candidate):
            continue
        load_dotenv(candidate, override=False)
        dotenv_loaded = True
        print(f"[gk_cfg] dotenv_loaded path={candidate} override=False", flush=True)

    cfg = load_ai_gatekeeper_config()
    _warn_alias_conflicts()
    print(
        f"[gk_cfg] resolved "
        f"AI_MIN_PUMP_PROB_ARM={cfg.ai_min_pump_prob_arm:.3f}({ _env_source(before, 'AI_MIN_PUMP_PROB_ARM') }) "
        f"GK_PROB_THRESHOLD={cfg.gk_prob_threshold:.3f}({ _env_source(before, 'GK_PROB_THRESHOLD') }) "
        f"AI_WATCH_SCORE_MIN={cfg.ai_watch_score_min:.3f}({ _env_source(before, 'AI_WATCH_SCORE_MIN') }) "
        f"GK_WATCH_SCORE_THRESHOLD={cfg.gk_watch_score_threshold:.3f}({ _env_source(before, 'GK_WATCH_SCORE_THRESHOLD') }) "
        f"OI_ENFORCE_STAGE={cfg.oi_enforce_stage}({ _env_source(before, 'OI_ENFORCE_STAGE') }) "
        f"REQUIRE_OI_ON_ARM={cfg.require_oi_on_arm}({ _env_source(before, 'REQUIRE_OI_ON_ARM') }) "
        f"AI_BOOTSTRAP_MODE={cfg.ai_bootstrap_mode}({ _env_source(before, 'AI_BOOTSTRAP_MODE') }) "
        f"dotenv_used={dotenv_loaded}",
        flush=True,
    )
    return cfg


def _clean_logged_model_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    cleaned = dict(metrics or {})
    fit_errors = cleaned.get("fit_errors")
    if isinstance(fit_errors, list) and lightgbm_available():
        filtered = [err for err in fit_errors if "No module named 'lightgbm'" not in str(err)]
        if filtered:
            cleaned["fit_errors"] = filtered
        else:
            cleaned.pop("fit_errors", None)
        cleaned["lightgbm_ok"] = True
    return cleaned


class AIGatekeeperService:
    def __init__(self, cfg: AIGatekeeperConfig) -> None:
        self.cfg = cfg
        self.watch_queue = RedisQueue(redis_url=cfg.redis_url, queue_key=cfg.redis_watch_queue_key)
        self.entry_queue = RedisQueue(redis_url=cfg.redis_url, queue_key=cfg.redis_entry_queue_key)
        self.store = PumpAIStore(cfg.ai_data_path)

        self.http_client = httpx.AsyncClient(timeout=cfg.http_timeout)
        self.rest = BinanceFuturesREST(
            client=self.http_client,
            key="",
            secret="",
            base=cfg.binance_fapi_http_base,
            timeout=cfg.http_timeout,
            working_type_default="MARK_PRICE",
        )
        self.oi_provider = OpenInterestProvider(rest=self.rest, ttl_sec=cfg.oi_cache_ttl_sec)

        self.model_bundle: ModelBundle | None = None
        self.version_mtime: float = 0.0
        self.last_train_ts_ms: int = 0
        self.labels_since_train: int = 0
        self._last_db_stats_payload: str = ""
        self.processed_count: int = 0
        self.armed_count: int = 0
        self.hold_count: int = 0
        self.signals_published_count: int = 0
        self.valid_futures_symbols: set[str] = set()

    async def close(self) -> None:
        await self.watch_queue.close()
        await self.entry_queue.close()
        await self.http_client.aclose()
        self.store.close()

    def _current_model_version(self) -> str:
        if self.model_bundle is None:
            return "untrained"
        return self.model_bundle.model_version

    def _ensure_model_dirs(self) -> None:
        model_path = self.cfg.ai_model_path
        version_path = self.cfg.ai_model_version_path
        model_root = os.path.abspath(os.path.join(os.path.dirname(model_path), ".."))
        os.makedirs(os.path.dirname(model_path), exist_ok=True)
        os.makedirs(os.path.dirname(version_path), exist_ok=True)
        os.makedirs(os.path.join(model_root, "runs"), exist_ok=True)
        self._ensure_untrained_model_artifact()

    def _atomic_write_json(self, path: str, payload: dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp_path = f"{path}.tmp-{os.getpid()}"
        with open(temp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, separators=(",", ":"), sort_keys=True)
        os.replace(temp_path, path)

    def _atomic_write_pickle(self, path: str, payload: dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        temp_path = f"{path}.tmp-{os.getpid()}"
        with open(temp_path, "wb") as fh:
            pickle.dump(payload, fh)
        os.replace(temp_path, path)

    def _ensure_untrained_model_artifact(self) -> None:
        model_path = self.cfg.ai_model_path
        version_path = self.cfg.ai_model_version_path
        if os.path.exists(model_path) and os.path.exists(version_path):
            return

        created_ts_ms = utc_ms()
        payload = {
            "model": None,
            "model_type": "untrained",
            "model_version": "untrained",
            "feature_keys": [],
            "created_ts_ms": created_ts_ms,
            "metrics": {
                "samples": 0,
                "train_samples": 0,
                "val_samples": 0,
                "pos_rate": 0.0,
            },
        }
        version_payload = {
            "model_version": "untrained",
            "created_ts_ms": created_ts_ms,
            "metrics": payload["metrics"],
            "path": model_path,
        }
        if not os.path.exists(model_path):
            self._atomic_write_pickle(model_path, payload)
        if not os.path.exists(version_path):
            self._atomic_write_json(version_path, version_payload)

    def _git_sha(self) -> str:
        try:
            out = subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=os.path.dirname(os.path.abspath(__file__)),
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            value = out.strip()
            return value or "unknown"
        except Exception:
            return "unknown"

    def _write_model_info(self, bundle: ModelBundle) -> None:
        model_root = os.path.abspath(os.path.join(os.path.dirname(self.cfg.ai_model_path), ".."))
        current_info = os.path.join(os.path.dirname(self.cfg.ai_model_path), "model_info.json")
        run_info = os.path.join(model_root, "runs", bundle.model_version, "model_info.json")
        payload = {
            "version": bundle.model_version,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "algorithm": bundle.model_type,
            "features": list(bundle.feature_keys),
            "train_samples": int(bundle.metrics.get("train_samples", 0) or 0),
            "val_samples": int(bundle.metrics.get("val_samples", 0) or 0),
            "pos_rate": float(bundle.metrics.get("pos_rate", 0.0) or 0.0),
            "auc": bundle.metrics.get("auc"),
            "brier": bundle.metrics.get("brier"),
            "label_thresholds": {
                "horizon_min": int(self.cfg.label_horizon_min),
                "target_pct": float(self.cfg.label_target_pct),
                "pos_up_pct": float(self.cfg.label_pos_up_pct),
                "neg_up_pct": float(self.cfg.label_neg_up_pct),
                "max_dd_pct": float(self.cfg.label_max_dd_pct),
            },
            "gatekeeper_thresholds": {
                "watch_score_threshold": float(self.cfg.gk_watch_score_threshold),
                "prob_threshold": float(self.cfg.gk_prob_threshold),
                "enforce_min_pos": int(self.cfg.gk_enforce_min_pos),
                "enforce_min_samples": int(self.cfg.gk_enforce_min_samples),
                "fallback_allow_if_model_not_ready": bool(self.cfg.gk_fallback_allow_if_model_not_ready),
            },
            "git_sha": self._git_sha(),
        }
        self._atomic_write_json(current_info, payload)
        self._atomic_write_json(run_info, payload)

    def _min_pos_required(self, labeled_total: int) -> int:
        if self.cfg.ai_bootstrap_mode:
            return max(1, int(self.cfg.ai_min_pos_samples_bootstrap))
        return max(1, int(self.cfg.min_pos_for_train))

    def _bootstrap_model_current(self) -> bool:
        if self.model_bundle is None:
            return False
        return bool(self.model_bundle.metrics.get("bootstrap_model", False))

    def _effective_prob_threshold(self, *, enforce: bool) -> float:
        threshold = float(self.cfg.gk_prob_threshold)
        if enforce and self._bootstrap_model_current():
            threshold = max(threshold, float(self.cfg.gk_bootstrap_prob_threshold))
        return threshold

    def _log_db_stats(self, *, prefix: str) -> dict[str, Any]:
        stats = get_db_stats(self.cfg.ai_data_path)
        stats["source"] = prefix
        stats["last_train_ts"] = int(self.last_train_ts_ms or 0)
        stats["model_type_current"] = self.model_bundle.model_type if self.model_bundle else "untrained"
        stats["bootstrap_model"] = self._bootstrap_model_current()
        stats["effective_prob_threshold"] = round(
            self._effective_prob_threshold(enforce=bool(self.cfg.ai_enforce)),
            4,
        )
        payload = json.dumps(stats, separators=(",", ":"), sort_keys=True)
        self._last_db_stats_payload = payload
        print(f"[ai_gatekeeper] db_stats {payload}", flush=True)
        return stats

    async def _queue_stats(self) -> dict[str, Any]:
        try:
            watch_type = await self.watch_queue.client.type(self.cfg.redis_watch_queue_key)
            watch_len = (
                int(await self.watch_queue.client.llen(self.cfg.redis_watch_queue_key))
                if watch_type == "list"
                else 0
            )
        except Exception:
            watch_type = "error"
            watch_len = 0
        try:
            signals_type = await self.entry_queue.client.type(self.cfg.redis_entry_queue_key)
            signals_len = (
                int(await self.entry_queue.client.llen(self.cfg.redis_entry_queue_key))
                if signals_type == "list"
                else 0
            )
        except Exception:
            signals_type = "error"
            signals_len = 0
        if signals_type == "none":
            # Queue key may not exist yet even though logical queue is a Redis list.
            signals_type = "list"
        return {
            "watch_type": watch_type,
            "watch_len": watch_len,
            "signals_type": signals_type,
            "signals_len": signals_len,
            "processed_count": self.processed_count,
            "armed_count": self.armed_count,
            "hold_count": self.hold_count,
            "signals_published_count": self.signals_published_count,
        }

    def _log_effective_thresholds(self) -> None:
        print(
            f"[ai_gatekeeper] thresholds "
            f"GK_WATCH_SCORE_THRESHOLD={self.cfg.gk_watch_score_threshold:.3f} "
            f"GK_PROB_THRESHOLD={self.cfg.gk_prob_threshold:.3f} "
            f"GK_BOOTSTRAP_PROB_THRESHOLD={self.cfg.gk_bootstrap_prob_threshold:.3f} "
            f"GK_TRAIN_DIRECTION={self.cfg.gk_train_direction} "
            f"GK_DEBUG_FORCE_ARM_ABOVE_PROB={self.cfg.gk_debug_force_arm_above_prob} "
            f"GK_ENFORCE_MIN_POS={self.cfg.gk_enforce_min_pos} "
            f"GK_ENFORCE_MIN_SAMPLES={self.cfg.gk_enforce_min_samples} "
            f"GK_FALLBACK_ALLOW_IF_MODEL_NOT_READY={self.cfg.gk_fallback_allow_if_model_not_ready} "
            f"OI_ENFORCE_STAGE={self.cfg.oi_enforce_stage} "
            f"REQUIRE_OI_ON_ARM={self.cfg.require_oi_on_arm} "
            f"ALLOW_OI_UNKNOWN_ON_ARM={self.cfg.allow_oi_unknown_on_arm} "
            f"MIN_OI_USDT={self.cfg.oi_min_usdt:.3f} "
            f"MIN_OI_TO_VOL_RATIO={self.cfg.oi_min_to_vol_ratio:.6f} "
            f"LABEL_POS_UP_PCT={self.cfg.label_pos_up_pct:.3f} "
            f"LABEL_NEG_UP_PCT={self.cfg.label_neg_up_pct:.3f} "
            f"LABEL_MAX_DD_PCT={self.cfg.label_max_dd_pct:.3f} "
            f"LABEL_HORIZON_MIN={self.cfg.label_horizon_min} "
            f"MIN_SAMPLES_FOR_TRAIN={self.cfg.min_samples_for_train} "
            f"MIN_POS_FOR_TRAIN={self.cfg.min_pos_for_train} "
            f"AI_BOOTSTRAP_MODE={self.cfg.ai_bootstrap_mode} "
            f"AI_MIN_POS_SAMPLES_BOOTSTRAP={self.cfg.ai_min_pos_samples_bootstrap} "
            f"TRAIN_MAX_NEG_TO_POS_RATIO={self.cfg.train_max_neg_to_pos_ratio}",
            flush=True,
        )

    def _sanitize_symbol(self, symbol: str) -> tuple[str | None, str]:
        rest_symbol = _to_rest_symbol(symbol)
        if not SYMBOL_RE.fullmatch(rest_symbol or ""):
            return None, "invalid_symbol_regex"
        if self.valid_futures_symbols and rest_symbol not in self.valid_futures_symbols:
            return None, "symbol_not_in_futures_exchange_info"
        return rest_symbol, "ok"

    async def _load_valid_futures_symbols(self) -> None:
        try:
            payload = await self.rest.exchange_info()
        except Exception as exc:
            print(f"[ai_gatekeeper] symbol_universe_load_failed err={exc}", flush=True)
            return
        symbols: set[str] = set()
        for row in payload.get("symbols", []) if isinstance(payload, dict) else []:
            if not isinstance(row, dict):
                continue
            symbol = str(row.get("symbol", "")).upper().strip()
            if not symbol:
                continue
            if str(row.get("status", "")).upper() != "TRADING":
                continue
            if str(row.get("quoteAsset", "")).upper() != "USDT":
                continue
            if str(row.get("contractType", "")).upper() != "PERPETUAL":
                continue
            if SYMBOL_RE.fullmatch(symbol):
                symbols.add(symbol)
        self.valid_futures_symbols = symbols
        print(
            f"[ai_gatekeeper] symbol_universe_loaded count={len(self.valid_futures_symbols)}",
            flush=True,
        )

    def _static_arm_filter_ok(self, event: ArmWatchEventV1) -> tuple[bool, str]:
        filters = dict(event.filters_snapshot or {})
        arm_veto_raw = filters.get("arm_veto_reasons", [])
        arm_veto_reasons: list[str] = []
        if isinstance(arm_veto_raw, list):
            arm_veto_reasons = [str(x) for x in arm_veto_raw if str(x).strip()]
        elif isinstance(arm_veto_raw, str) and arm_veto_raw.strip():
            arm_veto_reasons = [s for s in arm_veto_raw.split(",") if s.strip()]
        if arm_veto_reasons:
            return False, f"arm_veto|{arm_veto_reasons[0]}"

        funding_ok = filters.get("funding_ok", True)
        if isinstance(funding_ok, str):
            funding_ok = funding_ok.strip().lower() in {"1", "true", "yes", "on"}
        if not bool(funding_ok):
            return False, f"funding_arm_block|{filters.get('funding_reason', 'funding_failed')}"
        return True, "static_arm_filters_ok"

    async def _evaluate_oi_gate(self, *, symbol: str, event: ArmWatchEventV1) -> tuple[bool, str, dict[str, Any]]:
        debug: dict[str, Any] = {
            "oi_usdt": None,
            "oi_age_s": None,
            "min_oi_usdt": float(self.cfg.oi_min_usdt),
            "min_oi_to_vol_ratio": float(self.cfg.oi_min_to_vol_ratio),
            "oi_to_vol_ratio": None,
            "oi_source": None,
            "oi_error": None,
            "oi_unknown": False,
        }

        if self.cfg.oi_enforce_stage == "off":
            return True, "oi_gate_off", debug

        quote_volume_24h = _safe_float((event.filters_snapshot or {}).get("quote_volume_24h"), 0.0)
        oi_quote = await self.oi_provider.get(symbol)
        debug["oi_usdt"] = oi_quote.oi_usdt
        debug["oi_age_s"] = round(oi_quote.age_seconds(), 3)
        debug["oi_source"] = oi_quote.oi_source
        debug["oi_error"] = oi_quote.oi_error

        if oi_quote.oi_usdt is not None and quote_volume_24h > 0:
            debug["oi_to_vol_ratio"] = oi_quote.oi_usdt / quote_volume_24h

        if oi_quote.oi_usdt is None:
            if self.cfg.require_oi_on_arm and not self.cfg.allow_oi_unknown_on_arm:
                return False, "oi_unavailable", debug
            debug["oi_unknown"] = True
            return True, "oi_unknown_allowed", debug

        if self.cfg.oi_min_usdt > 0 and oi_quote.oi_usdt < self.cfg.oi_min_usdt:
            return False, "oi_below_min_usdt", debug

        if self.cfg.oi_min_to_vol_ratio > 0:
            ratio = debug["oi_to_vol_ratio"]
            if ratio is None:
                return False, "oi_ratio_unavailable", debug
            if float(ratio) < self.cfg.oi_min_to_vol_ratio:
                return False, "oi_ratio_below_min", debug

        return True, "oi_ok", debug

    def reload_model_if_needed(self, force: bool = False) -> None:
        path = self.cfg.ai_model_version_path
        mtime = 0.0
        if os.path.exists(path):
            try:
                mtime = os.path.getmtime(path)
            except Exception:
                mtime = 0.0
        if not force and self.model_bundle is not None and mtime <= self.version_mtime:
            return

        bundle = load_model_bundle(self.cfg.ai_model_path, self.cfg.ai_model_version_path)
        if bundle is None:
            if force:
                print(
                    f"[ai_gatekeeper] model not found path={self.cfg.ai_model_path}; using score fallback",
                    flush=True,
                )
            self.model_bundle = None
            self.version_mtime = mtime
            return

        self.model_bundle = bundle
        self.version_mtime = mtime
        self.last_train_ts_ms = int(bundle.created_ts_ms or 0)
        logged_metrics = _clean_logged_model_metrics(bundle.metrics)
        print(
            f"[ai_gatekeeper] model loaded version={bundle.model_version} type={bundle.model_type} "
            f"features={len(bundle.feature_keys)} metrics={logged_metrics}",
            flush=True,
        )

    def _extract_features(self, event: ArmWatchEventV1) -> dict[str, float]:
        features = dict(event.features or {})
        filters = dict(event.filters_snapshot or {})
        meta = dict(event.meta or {})

        features["score"] = _safe_float(event.score, 0.0)
        features["trigger_price"] = _safe_float(event.entry.trigger_price, 0.0)
        features["direction_is_long"] = 1.0 if str(event.direction).upper() == "LONG" else 0.0
        features["symbol_bucket"] = float(_hash_bucket(event.symbol.upper()))

        for key in (
            "spread_bps",
            "recent_pump_pct",
            "entry_distance_pct",
            "funding_rate",
            "oi_change_pct",
            "vol_usdt",
            "quote_volume_24h",
            "price_change_pct_24h",
            "vol_ratio_watch",
            "vol_ratio_entry",
            "ret_1m_pct",
            "ret_3m_pct",
            "ret_5m_pct",
            "rsi",
            "rsi_slope",
            "bb_pct_b",
            "price_pos",
            "atr_proxy_pct",
            "btc_ret_1m_pct",
        ):
            if key not in features:
                if key in filters:
                    features[key] = _safe_float(filters.get(key), 0.0)
                elif key in meta:
                    features[key] = _safe_float(meta.get(key), 0.0)
                else:
                    features[key] = 0.0

        for key, value in list(features.items()):
            features[key] = _safe_float(value, 0.0)
        return features

    async def process_watch_event(self, payload: str) -> None:
        try:
            event = ArmWatchEventV1.from_json(payload)
        except Exception as exc:
            print(f"[ai_gatekeeper] drop invalid ARM_WATCH payload err={exc}", flush=True)
            return
        self.processed_count += 1
        symbol, symbol_reason = self._sanitize_symbol(event.symbol)
        if symbol is None:
            self.hold_count += 1
            print(
                f"[SYMBOL_DROP] reason={symbol_reason} sym={event.symbol} candidate_id={event.candidate_id}",
                flush=True,
            )
            return

        features = self._extract_features(event)
        self.store.upsert_candidate(
            candidate_id=event.candidate_id,
            ts_ms=event.ts_utc_ms,
            symbol=symbol,
            direction=event.direction,
            score=event.score,
            features=features,
            trigger_price=event.entry.trigger_price,
            horizon_min=self.cfg.label_horizon_min,
            target_pct=self.cfg.label_target_pct,
            max_dd_pct=self.cfg.label_max_dd_pct,
            raw_json=payload,
        )

        if not self.cfg.ai_gatekeeper_enabled:
            arm_event = build_arm_entry_event(
                symbol=symbol,
                direction=event.direction,
                confidence=event.confidence,
                score=event.score,
                notional_usdt=event.notional_usdt,
                leverage=event.leverage,
                trigger_price=event.entry.trigger_price,
                max_entry_distance_pct=event.entry.max_entry_distance_pct,
                expires_at_utc_ms=event.entry.expires_at_utc_ms,
                sl_pct=event.exits.sl_pct,
                tp_pct=event.exits.tp_pct,
                enable_tp=event.exits.enable_tp,
                enable_trailing=event.exits.enable_trailing,
                trail_activate_pct=event.exits.trail_activate_pct,
                trail_callback_rate=event.exits.trail_callback_rate,
                working_type=event.exits.working_type,
                filters_snapshot=dict(event.filters_snapshot or {}),
                meta=dict(event.meta or {}),
                ts_utc_ms=utc_ms(),
                signal_id=event.candidate_id,
            )
            await self.entry_queue.publish(arm_event.to_json())
            self.signals_published_count += 1
            print(
                f"[GK_PUB] mode=disabled_passthrough candidate_id={event.candidate_id} "
                f"signals_key={self.cfg.redis_entry_queue_key} op=RPUSH ok=1",
                flush=True,
            )
            return

        self.reload_model_if_needed()
        score_value = float(event.score)
        pump_prob = predict_pump_prob(self.model_bundle, features)
        prob_source = "model"
        if self.cfg.gk_force_prob is not None:
            pump_prob = float(self.cfg.gk_force_prob)
            prob_source = "forced"
        model_version = self._current_model_version()
        label_stats = self.store.get_label_counts(horizon_min=self.cfg.label_horizon_min)
        pos_label_count = int(label_stats.get("pos_label_count", 0) or 0)
        neg_label_count = int(label_stats.get("neg_label_count", 0) or 0)

        trained_samples = 0
        if self.model_bundle is not None:
            trained_samples = int(
                self.model_bundle.metrics.get(
                    "sampled_samples",
                    self.model_bundle.metrics.get("samples", 0),
                )
                or 0
            )

        model_ready = (
            trained_samples >= int(self.cfg.gk_enforce_min_samples)
            and pos_label_count >= int(self.cfg.gk_enforce_min_pos)
        )
        enforce = bool(self.cfg.ai_enforce and model_ready)
        fallback_enabled = bool(self.cfg.gk_fallback_allow_if_model_not_ready)
        watch_threshold = float(self.cfg.gk_watch_score_threshold)
        prob_threshold = self._effective_prob_threshold(enforce=enforce)
        bootstrap_model_current = self._bootstrap_model_current()
        debug_force_threshold = self.cfg.gk_debug_force_arm_above_prob
        reasons: list[str] = []
        decision = "HOLD"
        effective_prob = float(pump_prob)
        if enforce:
            if pump_prob >= prob_threshold:
                decision = "ARM"
                reasons.append("prob_threshold_pass")
            else:
                reasons.append("prob_below_threshold")
        else:
            if fallback_enabled and score_value >= watch_threshold:
                decision = "ARM"
                reasons.append("model_not_ready_fallback")
                effective_prob = score_value
                prob_source = "score_fallback"
            else:
                reasons.append("model_not_ready_hold")

        debug_forced = False
        if (
            decision != "ARM"
            and debug_force_threshold is not None
            and float(pump_prob) >= float(debug_force_threshold)
        ):
            decision = "ARM"
            reasons.append("debug_force_prob_threshold_pass")
            debug_forced = True

        publish_mode = "enforce_ready"
        oi_debug: dict[str, Any] = {
            "oi_usdt": None,
            "oi_age_s": None,
            "min_oi_usdt": float(self.cfg.oi_min_usdt),
            "min_oi_to_vol_ratio": float(self.cfg.oi_min_to_vol_ratio),
            "oi_to_vol_ratio": None,
            "oi_source": None,
            "oi_error": None,
            "oi_unknown": False,
        }
        if self.cfg.ai_enforce:
            if decision != "ARM":
                publish_mode = "hold"
            else:
                arm_stage_ok, arm_stage_reason = self._static_arm_filter_ok(event)
                if not arm_stage_ok:
                    decision = "HOLD"
                    reasons.append(arm_stage_reason)
                    debug_forced = False
                    publish_mode = "hold"
                elif not enforce:
                    publish_mode = "debug_force" if debug_forced else "fallback_not_ready"
                else:
                    publish_mode = "debug_force" if debug_forced else "enforce_ready"
            if decision == "ARM" and publish_mode != "hold":
                oi_ok, oi_reason, oi_debug = await self._evaluate_oi_gate(symbol=symbol, event=event)
                if not oi_ok:
                    decision = "HOLD"
                    reasons.append(f"oi_arm_block|{oi_reason}")
                    publish_mode = "hold"
                elif oi_reason == "oi_unknown_allowed":
                    reasons.append("oi_unknown_allowed")
        else:
            if decision != "ARM":
                decision = "ARM"
                reasons.append("shadow_passthrough")
            publish_mode = "shadow_passthrough"

        if decision == "ARM":
            self.armed_count += 1
        else:
            self.hold_count += 1
        final_reason = ",".join(reasons) if reasons else ("prob_threshold_pass" if decision == "ARM" else "hold")

        self.store.insert_inference(
            infer_id=str(uuid.uuid4()),
            candidate_id=event.candidate_id,
            model_version=model_version,
            pump_prob=effective_prob,
            decision=decision,
            ts_ms=utc_ms(),
        )
        print(
            f"[GK] sym={symbol} dir={event.direction} score={score_value:.3f} "
            f"watch_score_min={watch_threshold:.3f} prob={pump_prob:.4f} prob_threshold={prob_threshold:.3f} "
            f"bootstrap_model={bootstrap_model_current} "
            f"model_ready={model_ready} enforce={enforce} pos_label_count={pos_label_count} "
            f"trained_samples={trained_samples} fallback_enabled={fallback_enabled} "
            f"debug_force_threshold={debug_force_threshold} debug_forced={debug_forced} "
            f"decision={decision} reason={final_reason} candidate_id={event.candidate_id} "
            f"oi_stage={self.cfg.oi_enforce_stage} require_oi_on_arm={self.cfg.require_oi_on_arm} "
            f"allow_oi_unknown_on_arm={self.cfg.allow_oi_unknown_on_arm} "
            f"oi_usdt={oi_debug.get('oi_usdt')} oi_age_s={oi_debug.get('oi_age_s')} "
            f"min_oi_usdt={oi_debug.get('min_oi_usdt')} min_oi_to_vol_ratio={oi_debug.get('min_oi_to_vol_ratio')} "
            f"oi_to_vol_ratio={oi_debug.get('oi_to_vol_ratio')} oi_error={oi_debug.get('oi_error')}",
            flush=True,
        )

        if decision != "ARM":
            return
        if publish_mode == "hold":
            return

        arm_meta = dict(event.meta or {})
        arm_meta.update(
            {
                "candidate_id": event.candidate_id,
                "pump_prob": effective_prob,
                "pump_prob_model": float(pump_prob),
                "pump_prob_source": prob_source,
                "model_version": model_version,
                "gatekeeper_decision": decision,
                "gatekeeper_reason": final_reason,
                "gk_watch_threshold": watch_threshold,
                "gk_prob_threshold": prob_threshold,
                "bootstrap_model": self._bootstrap_model_current(),
                "model_ready": model_ready,
                "enforce": enforce,
                "pos_label_count": pos_label_count,
                "neg_label_count": neg_label_count,
                "trained_samples": trained_samples,
                "debug_force": debug_forced,
                "debug_force_threshold": debug_force_threshold,
                "oi_debug": oi_debug,
                "oi_unknown": bool(oi_debug.get("oi_unknown", False)),
            }
        )

        arm_event = build_arm_entry_event(
            symbol=symbol,
            direction=event.direction,
            confidence=event.confidence,
            score=event.score,
            notional_usdt=event.notional_usdt,
            leverage=event.leverage,
            trigger_price=event.entry.trigger_price,
            max_entry_distance_pct=event.entry.max_entry_distance_pct,
            expires_at_utc_ms=event.entry.expires_at_utc_ms,
            sl_pct=event.exits.sl_pct,
            tp_pct=event.exits.tp_pct,
            enable_tp=event.exits.enable_tp,
            enable_trailing=event.exits.enable_trailing,
            trail_activate_pct=event.exits.trail_activate_pct,
            trail_callback_rate=event.exits.trail_callback_rate,
            working_type=event.exits.working_type,
            filters_snapshot=dict(event.filters_snapshot or {}),
            meta=arm_meta,
            ts_utc_ms=utc_ms(),
            signal_id=event.candidate_id,
        )
        await self.entry_queue.publish(arm_event.to_json())
        self.signals_published_count += 1
        print(
            f"[GK_PUB] mode={publish_mode} signals_key={self.cfg.redis_entry_queue_key} op=RPUSH ok=1 "
            f"signal_id={arm_event.signal_id} symbol={arm_event.symbol} dir={arm_event.direction} "
            f"decision={decision} pump_prob={effective_prob:.4f}",
            flush=True,
        )

    async def consume_loop(self) -> None:
        while True:
            payload = await self.watch_queue.consume(self.cfg.brpop_timeout_sec)
            if payload is None:
                continue
            try:
                await self.process_watch_event(payload)
            except Exception as exc:
                print(f"[ai_gatekeeper] process error err={exc}", flush=True)

    async def compute_labels(
        self,
        *,
        limit: int,
        max_scan_limit: int | None = None,
        lookback_days: int | None = None,
    ) -> dict[str, int]:
        lookback_days_eff = int(lookback_days if lookback_days is not None else self.cfg.ai_label_lookback_days)
        lookback_ms = lookback_days_eff * 24 * 60 * 60 * 1000
        horizon_for_store = int(self.cfg.label_horizon_min or self.cfg.ai_pump_horizon_min)
        horizon_ms = int(horizon_for_store * 60_000)
        cutoff = utc_ms() - horizon_ms
        scan_limit = int(max_scan_limit if max_scan_limit is not None else self.cfg.ai_label_scan_limit)
        rows = self.store.unlabeled_candidates_older_than(
            cutoff,
            min(int(limit), scan_limit),
            horizon_min=horizon_for_store,
            lookback_ms=lookback_ms,
        )
        if not rows:
            return {"processed": 0, "success": 0, "fail": 0, "ambiguous": 0, "insufficient_bars": 0}

        result = {"processed": 0, "success": 0, "fail": 0, "ambiguous": 0, "insufficient_bars": 0}
        kline_cache: dict[tuple[str, int, int, int], list[Any]] = {}
        pos_up_pct = float(self.cfg.label_pos_up_pct)
        neg_up_pct = float(self.cfg.label_neg_up_pct)
        max_dd_abs_pct = float(self.cfg.label_max_dd_pct)
        for row in rows:
            symbol = _to_rest_symbol(str(row["symbol"]))
            direction = str(row["direction"]).upper()
            candidate_ts = int(row["ts_ms"])
            if candidate_ts <= 0:
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="missing_entry_ts",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_for_store,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue
            horizon_min = int(row.get("horizon_min") or horizon_for_store)
            end_ts = candidate_ts + int(horizon_min * 60_000)

            limit_kl = max(12, horizon_min + 4)
            cache_key = (symbol, candidate_ts, end_ts, limit_kl)
            kl = kline_cache.get(cache_key)
            if kl is None:
                last_exc: Exception | None = None
                for attempt in range(3):
                    try:
                        kl = await self.rest.klines(
                            symbol=symbol,
                            interval="1m",
                            limit=limit_kl,
                            start_time=candidate_ts,
                            end_time=end_ts + 60_000,
                        )
                        kline_cache[cache_key] = kl
                        break
                    except Exception as exc:
                        last_exc = exc
                        await asyncio.sleep(0.25 * (attempt + 1))
                if kl is None:
                    exc = last_exc if last_exc is not None else Exception("kline_fetch_failed")
                    print(
                        f"[ai_gatekeeper] label fetch failed candidate={row['candidate_id']} symbol={symbol} err={exc}",
                        flush=True,
                    )
                    self.store.upsert_label(
                        candidate_id=row["candidate_id"],
                        label=None,
                        reason="insufficient_bars",
                        entry_ref_price=None,
                        max_up_pct=None,
                        max_dd_pct=None,
                        horizon_min=horizon_min,
                    )
                    result["processed"] += 1
                    result["insufficient_bars"] += 1
                    continue
                await asyncio.sleep(0.03)

            try:
                if not isinstance(kl, list):
                    raise ValueError("klines_not_list")
            except Exception as exc:
                print(
                    f"[ai_gatekeeper] label fetch failed candidate={row['candidate_id']} symbol={symbol} err={exc}",
                    flush=True,
                )
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_min,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            if not isinstance(kl, list) or len(kl) < 2:
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_min,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            try:
                trigger_price = _safe_float(row.get("trigger_price"), 0.0)
                entry_ref = trigger_price if trigger_price > 0 else _safe_float(kl[0][4], 0.0)
                highs = [_safe_float(k[2], 0.0) for k in kl]
                lows = [_safe_float(k[3], 0.0) for k in kl]
            except Exception:
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_min,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue
            if entry_ref <= 0:
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="insufficient_bars",
                    entry_ref_price=None,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_min,
                )
                result["processed"] += 1
                result["insufficient_bars"] += 1
                continue

            max_high = max(highs)
            min_low = min(lows)
            if direction == "SHORT":
                favorable_pct = (entry_ref - min_low) / entry_ref * 100.0
                dd_abs_pct = max(0.0, (max_high - entry_ref) / entry_ref * 100.0)
            elif direction == "LONG":
                favorable_pct = (max_high - entry_ref) / entry_ref * 100.0
                dd_abs_pct = max(0.0, (entry_ref - min_low) / entry_ref * 100.0)
            else:
                self.store.upsert_label(
                    candidate_id=row["candidate_id"],
                    label=None,
                    reason="unsupported_direction",
                    entry_ref_price=entry_ref,
                    max_up_pct=None,
                    max_dd_pct=None,
                    horizon_min=horizon_min,
                )
                result["processed"] += 1
                continue
            max_dd_pct = -dd_abs_pct

            label: int | None
            reason: str
            if favorable_pct >= pos_up_pct and max_dd_pct >= -max_dd_abs_pct:
                label = 1
                reason = "success"
                result["success"] += 1
            elif favorable_pct < neg_up_pct or max_dd_pct < -max_dd_abs_pct:
                label = 0
                reason = "fail"
                result["fail"] += 1
            else:
                label = None
                reason = "ambiguous"
                result["ambiguous"] += 1

            self.store.upsert_label(
                candidate_id=row["candidate_id"],
                label=label,
                reason=reason,
                entry_ref_price=entry_ref,
                max_up_pct=favorable_pct,
                max_dd_pct=max_dd_pct,
                horizon_min=horizon_min,
                mfe_pct=favorable_pct,
                mae_pct=max_dd_pct,
            )
            result["processed"] += 1

        return result

    async def backfill_labels(
        self,
        *,
        limit: int,
        max_per_min: int | None = None,
        lookback_days: int | None = None,
    ) -> dict[str, int]:
        target = max(0, int(limit))
        if target <= 0:
            return {"processed": 0, "success": 0, "fail": 0, "ambiguous": 0, "insufficient_bars": 0}

        total = {"processed": 0, "success": 0, "fail": 0, "ambiguous": 0, "insufficient_bars": 0}
        batch_size = max(1, int(max_per_min if max_per_min is not None else self.cfg.ai_label_max_per_min))
        while total["processed"] < target:
            remaining = target - total["processed"]
            batch = await self.compute_labels(
                limit=min(remaining, batch_size),
                max_scan_limit=max_per_min,
                lookback_days=lookback_days,
            )
            for key in total:
                total[key] += int(batch.get(key, 0))
            if int(batch.get("processed", 0)) == 0:
                break
        print(
            "[ai_gatekeeper] backfill_labels "
            f"processed={total['processed']} success={total['success']} fail={total['fail']} "
            f"ambiguous={total['ambiguous']} insufficient_bars={total['insufficient_bars']}",
            flush=True,
        )
        return total

    async def train_once(
        self,
        *,
        reason: str,
        min_samples_override: int | None = None,
        min_pos_override: int | None = None,
        force: bool = False,
    ) -> bool:
        horizon_for_store = int(self.cfg.label_horizon_min or self.cfg.ai_pump_horizon_min)
        rows = self.store.training_rows(horizon_min=horizon_for_store)
        raw_samples = len(rows)
        raw_positives = sum(int(r.get("label", 0)) for r in rows)
        raw_negatives = max(0, raw_samples - raw_positives)

        train_direction = str(self.cfg.gk_train_direction).lower()
        if train_direction == "long":
            rows = [r for r in rows if str(r.get("direction", "")).upper() == "LONG"]
        elif train_direction == "short":
            rows = [r for r in rows if str(r.get("direction", "")).upper() == "SHORT"]

        samples = len(rows)
        positives = sum(int(r.get("label", 0)) for r in rows)
        negatives = max(0, samples - positives)
        classes = {int(r.get("label", 0)) for r in rows}
        print(
            f"[ai_gatekeeper] train_direction mode={train_direction} "
            f"rows_before={raw_samples} pos_before={raw_positives} neg_before={raw_negatives} "
            f"rows_after={samples} pos_after={positives} neg_after={negatives}",
            flush=True,
        )
        db_stats = get_db_stats(self.cfg.ai_data_path)
        labeled_total = int(db_stats.get("labeled_total", 0) or 0)
        min_pos_required = int(min_pos_override) if min_pos_override is not None else self._min_pos_required(labeled_total)
        min_samples_required = int(min_samples_override) if min_samples_override is not None else int(self.cfg.min_samples_for_train)
        bootstrap_min_samples_required = max(20, int(self.cfg.ai_min_pos_samples_bootstrap) * 6)
        if self.cfg.ai_bootstrap_mode and min_samples_override is None:
            min_samples_required = min(min_samples_required, bootstrap_min_samples_required)
        bootstrap_model = bool(self.cfg.ai_bootstrap_mode and positives < int(self.cfg.ai_min_pos_samples))

        not_ready_reason: str | None = None
        if samples < min_samples_required:
            not_ready_reason = f"samples_low samples={samples} min_required={min_samples_required}"
        elif len(classes) < 2:
            not_ready_reason = f"single_class classes={sorted(classes)} samples={samples} positives={positives}"
        elif positives < min_pos_required:
            not_ready_reason = (
                f"positives_low positives={positives} min_pos_required={min_pos_required} labeled_total={labeled_total}"
            )

        if not_ready_reason and not force:
            print(
                f"[ai_gatekeeper] model_not_ready trigger={reason} reason={not_ready_reason}",
                flush=True,
            )
            return False
        if not_ready_reason and force:
            print(
                f"[ai_gatekeeper] model_warmup_force trigger={reason} reason={not_ready_reason}",
                flush=True,
            )

        bundle = train_and_save_model(
            rows=rows,
            min_prob_threshold=self.cfg.gk_prob_threshold,
            model_path=self.cfg.ai_model_path,
            version_path=self.cfg.ai_model_version_path,
            max_neg_to_pos_ratio=self.cfg.train_max_neg_to_pos_ratio,
            extra_metrics={
                "horizon_min": horizon_for_store,
                "gk_train_direction": train_direction,
                "raw_label_samples": samples,
                "raw_pos_count": positives,
                "raw_neg_count": negatives,
                "raw_label_samples_before_direction_filter": raw_samples,
                "raw_pos_count_before_direction_filter": raw_positives,
                "raw_neg_count_before_direction_filter": raw_negatives,
                "min_samples_for_train": min_samples_required,
                "bootstrap_min_samples_for_train": bootstrap_min_samples_required,
                "min_pos_for_train": min_pos_required,
                "bootstrap_model": bootstrap_model,
                "gk_prob_threshold": float(self.cfg.gk_prob_threshold),
                "gk_bootstrap_prob_threshold": float(self.cfg.gk_bootstrap_prob_threshold),
                "gk_watch_score_threshold": float(self.cfg.gk_watch_score_threshold),
                "gk_enforce_min_pos": int(self.cfg.gk_enforce_min_pos),
                "label_pos_up_pct": float(self.cfg.label_pos_up_pct),
                "label_neg_up_pct": float(self.cfg.label_neg_up_pct),
                "label_max_dd_pct": float(self.cfg.label_max_dd_pct),
                "model_state": "warmup" if force and not_ready_reason else "ready",
                "forced_train": bool(force),
            },
        )
        self.store.insert_model(
            model_version=bundle.model_version,
            created_ts_ms=bundle.created_ts_ms,
            metrics=bundle.metrics,
            path=os.path.join(
                os.path.abspath(os.path.join(os.path.dirname(self.cfg.ai_model_path), "..")),
                "runs",
                bundle.model_version,
                "model.pkl",
            ),
        )
        self.model_bundle = bundle
        self.last_train_ts_ms = utc_ms()
        self.labels_since_train = 0
        self._write_model_info(bundle)
        try:
            self.version_mtime = os.path.getmtime(self.cfg.ai_model_version_path)
        except Exception:
            self.version_mtime = time.time()

        print(
            f"[ai_gatekeeper] model trained reason={reason} version={bundle.model_version} "
            f"type={bundle.model_type} metrics={bundle.metrics}",
            flush=True,
        )
        return True

    async def label_loop(self) -> None:
        while True:
            try:
                labeled = await self.compute_labels(limit=self.cfg.ai_label_max_per_min)
                if labeled["processed"] > 0:
                    self.labels_since_train += labeled["processed"]
                    print(
                        "[ai_gatekeeper] labels_computed="
                        f"{labeled['processed']} success={labeled['success']} fail={labeled['fail']} "
                        f"ambiguous={labeled['ambiguous']} insufficient_bars={labeled['insufficient_bars']} "
                        f"labels_since_train={self.labels_since_train}",
                        flush=True,
                    )
                if self.labels_since_train >= self.cfg.ai_train_every_n_new_labels:
                    await self.train_once(reason="new_labels_threshold")
            except Exception as exc:
                print(f"[ai_gatekeeper] label loop error err={exc}", flush=True)
            await asyncio.sleep(60.0)

    async def db_stats_loop(self) -> None:
        while True:
            try:
                self._log_db_stats(prefix="periodic")
                qstats = await self._queue_stats()
                print(
                    f"[ai_gatekeeper] queue_stats {json.dumps(qstats, separators=(',', ':'), sort_keys=True)}",
                    flush=True,
                )
                print(
                    f"[gk_stats] processed={self.processed_count} arm={self.armed_count} "
                    f"hold={self.hold_count} published={self.signals_published_count} "
                    f"signals_len={qstats.get('signals_len', 0)}",
                    flush=True,
                )
                try:
                    await self.entry_queue.client.set(
                        self.cfg.gk_stats_key,
                        json.dumps(
                            {
                                "processed": self.processed_count,
                                "arm": self.armed_count,
                                "hold": self.hold_count,
                                "published": self.signals_published_count,
                                "signals_len": int(qstats.get("signals_len", 0) or 0),
                                "ts_ms": utc_ms(),
                            },
                            separators=(",", ":"),
                            sort_keys=True,
                        ),
                        ex=3600,
                    )
                except Exception:
                    pass
            except Exception as exc:
                print(f"[ai_gatekeeper] db_stats loop error err={exc}", flush=True)
            await asyncio.sleep(60.0)

    async def trainer_loop(self) -> None:
        while True:
            wait_s = seconds_until_daily_hour(self.cfg.ai_train_daily_utc_hour)
            print(
                f"[ai_gatekeeper] next_daily_train_utc_hour={self.cfg.ai_train_daily_utc_hour} in={wait_s:.0f}s",
                flush=True,
            )
            await asyncio.sleep(wait_s)
            try:
                await self.train_once(reason="daily_schedule")
            except Exception as exc:
                print(f"[ai_gatekeeper] trainer error err={exc}", flush=True)

    async def bootstrap_training(self) -> None:
        try:
            labeled = await self.compute_labels(limit=self.cfg.ai_bootstrap_labels_per_start)
            print(
                "[ai_gatekeeper] bootstrap labels_computed="
                f"{labeled['processed']} success={labeled['success']} fail={labeled['fail']} "
                f"ambiguous={labeled['ambiguous']} insufficient_bars={labeled['insufficient_bars']}",
                flush=True,
            )
            if labeled["processed"] > 0:
                self.labels_since_train += labeled["processed"]
            await self.train_once(reason="bootstrap")
        except Exception as exc:
            print(f"[ai_gatekeeper] bootstrap training error err={exc}", flush=True)

    async def run(self) -> None:
        self._ensure_model_dirs()
        await self.watch_queue.connect_with_retry()
        await self.entry_queue.connect_with_retry()
        await self.rest.ping_time_sync()
        await self._load_valid_futures_symbols()
        self.reload_model_if_needed(force=True)
        startup_qstats = await self._queue_stats()
        print(
            f"[ai_gatekeeper] queue_startup {json.dumps(startup_qstats, separators=(',', ':'), sort_keys=True)} "
            f"watch_key={self.cfg.redis_watch_queue_key} signals_key={self.cfg.redis_entry_queue_key}",
            flush=True,
        )
        print(
            f"[gk_cfg] AI_WATCH_SCORE_MIN={self.cfg.ai_watch_score_min:.3f} "
            f"AI_MIN_PUMP_PROB_ARM={self.cfg.ai_min_pump_prob_arm:.3f} "
            f"PUMP_THR_VOL_RATIO_WATCH={_safe_float(os.getenv('PUMP_THR_VOL_RATIO_WATCH', '1.8'), 1.8):.3f} "
            f"SIGNAL_MODE={os.getenv('SIGNAL_MODE', 'watch').strip().lower()} "
            f"AI_BOOTSTRAP_MODE={self.cfg.ai_bootstrap_mode} "
            f"OI_ENFORCE_STAGE={self.cfg.oi_enforce_stage} "
            f"REQUIRE_OI_ON_ARM={self.cfg.require_oi_on_arm} "
            f"ALLOW_OI_UNKNOWN_ON_ARM={self.cfg.allow_oi_unknown_on_arm} "
            f"REDIS_WATCH_QUEUE_KEY={self.cfg.redis_watch_queue_key} "
            f"REDIS_QUEUE_KEY={self.cfg.redis_entry_queue_key}",
            flush=True,
        )

        print(
            f"[ai_gatekeeper] start enabled={self.cfg.ai_gatekeeper_enabled} enforce={self.cfg.ai_enforce} "
            f"watch_queue={self.cfg.redis_watch_queue_key} entry_queue={self.cfg.redis_entry_queue_key} "
            f"model_path={self.cfg.ai_model_path} db={self.cfg.ai_data_path} "
            f"oi_enforce_stage={self.cfg.oi_enforce_stage} require_oi_on_arm={self.cfg.require_oi_on_arm} "
            f"allow_oi_unknown_on_arm={self.cfg.allow_oi_unknown_on_arm} "
            f"oi_cache_ttl_sec={self.cfg.oi_cache_ttl_sec} min_oi_usdt={self.cfg.oi_min_usdt:.3f} "
            f"min_oi_to_vol_ratio={self.cfg.oi_min_to_vol_ratio:.6f} "
            f"gk_prob_threshold={self.cfg.gk_prob_threshold:.3f} gk_watch_score_threshold={self.cfg.gk_watch_score_threshold:.3f} "
            f"gk_bootstrap_prob_threshold={self.cfg.gk_bootstrap_prob_threshold:.3f} "
            f"gk_enforce_min_pos={self.cfg.gk_enforce_min_pos} "
            f"gk_enforce_min_samples={self.cfg.gk_enforce_min_samples} "
            f"gk_fallback_allow_if_model_not_ready={self.cfg.gk_fallback_allow_if_model_not_ready} "
            f"gk_force_prob={self.cfg.gk_force_prob} "
            f"min_pump_prob_arm={self.cfg.ai_min_pump_prob_arm:.3f} watch_score_min={self.cfg.ai_watch_score_min:.3f} "
            f"horizon_min={self.cfg.ai_pump_horizon_min} target_pct={self.cfg.ai_pump_target_pct:.3f} "
            f"max_dd_pct={self.cfg.ai_max_dd_before_pump_pct:.3f} "
            f"label_horizon_min={self.cfg.label_horizon_min} label_target_pct={self.cfg.label_target_pct:.3f} "
            f"label_pos_up_pct={self.cfg.label_pos_up_pct:.3f} label_neg_up_pct={self.cfg.label_neg_up_pct:.3f} "
            f"label_max_dd_pct={self.cfg.label_max_dd_pct:.3f} "
            f"label_max_per_min={self.cfg.ai_label_max_per_min} lookback_days={self.cfg.ai_label_lookback_days} "
            f"min_train_samples={self.cfg.min_samples_for_train} min_pos_samples={self.cfg.min_pos_for_train} "
            f"min_pos_samples_bootstrap={self.cfg.ai_min_pos_samples_bootstrap} "
            f"ai_bootstrap_mode={self.cfg.ai_bootstrap_mode} "
            f"min_pos_samples_bootstrap_until_labels={self.cfg.ai_min_pos_samples_bootstrap_until_labels} "
            f"train_every_n_new_labels={self.cfg.ai_train_every_n_new_labels} "
            f"train_max_neg_to_pos_ratio={self.cfg.train_max_neg_to_pos_ratio}",
            flush=True,
        )
        self._log_effective_thresholds()
        self._log_db_stats(prefix="startup")

        await self.bootstrap_training()
        await asyncio.gather(
            self.consume_loop(),
            self.label_loop(),
            self.trainer_loop(),
            self.db_stats_loop(),
        )


async def run_manual_train_now(
    *,
    backfill: int = 0,
    min_samples: int | None = None,
    min_pos: int | None = None,
    force: bool = False,
    max_per_min: int | None = None,
    lookback_days: int | None = None,
) -> int:
    cfg = load_cfg()
    svc = AIGatekeeperService(cfg)
    try:
        svc._ensure_model_dirs()
        svc.reload_model_if_needed(force=True)
        if int(backfill) > 0:
            labeled = await svc.backfill_labels(
                limit=int(backfill),
                max_per_min=max_per_min,
                lookback_days=lookback_days,
            )
            print(
                "[ai_gatekeeper.cli] labels_backfilled="
                f"{labeled['processed']} success={labeled['success']} fail={labeled['fail']} "
                f"ambiguous={labeled['ambiguous']} insufficient_bars={labeled['insufficient_bars']}",
                flush=True,
            )
        trained = await svc.train_once(
            reason="manual_train_now",
            min_samples_override=min_samples,
            min_pos_override=min_pos,
            force=force,
        )
        svc.reload_model_if_needed(force=True)
        model_type = svc.model_bundle.model_type if svc.model_bundle else "none"
        model_version = svc.model_bundle.model_version if svc.model_bundle else "untrained"
        bootstrap_model = bool((svc.model_bundle.metrics if svc.model_bundle else {}).get("bootstrap_model", False))
        model_path = cfg.ai_model_path
        version_path = cfg.ai_model_version_path
        if trained:
            print(
                f"[ai_gatekeeper.cli] saved model version={model_version} type={model_type} "
                f"model_path={model_path} version_path={version_path} bootstrap_model={bootstrap_model}",
                flush=True,
            )
            return 0
        print(
            f"[ai_gatekeeper.cli] train_now_done trained={trained} type={model_type} "
            f"bootstrap_model={bootstrap_model}",
            flush=True,
        )
        print("[ai_gatekeeper.cli] model_not_ready", flush=True)
        return 2
    except Exception as exc:
        print(f"[ai_gatekeeper.cli] train_now_error err={exc}", flush=True)
        return 1
    finally:
        await svc.close()


async def run_service() -> int:
    cfg = load_cfg()
    svc = AIGatekeeperService(cfg)
    try:
        await svc.run()
        return 0
    finally:
        await svc.close()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="ai_gatekeeper service and operations CLI")
    sub = parser.add_subparsers(dest="command")

    train_now = sub.add_parser(
        "train_now",
        help="One-shot label backfill + training run; writes model artifacts and exits",
    )
    train_now.add_argument("--backfill", type=int, default=0, help="Max labels to backfill before training")
    train_now.add_argument("--min-samples", type=int, default=None, help="Override minimum train sample gate")
    train_now.add_argument("--min-pos", type=int, default=None, help="Override minimum positive sample gate")
    train_now.add_argument("--force", action="store_true", help="Train even when readiness gates are not met")
    train_now.add_argument("--max-per-min", type=int, default=None, help="Backfill batch limit per loop")
    train_now.add_argument("--lookback-days", type=int, default=None, help="Backfill lookback window in days")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    if args.command == "train_now":
        return asyncio.run(
            run_manual_train_now(
                backfill=int(args.backfill or 0),
                min_samples=args.min_samples,
                min_pos=args.min_pos,
                force=bool(args.force),
                max_per_min=args.max_per_min,
                lookback_days=args.lookback_days,
            )
        )
    return asyncio.run(run_service())


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("bye", flush=True)
