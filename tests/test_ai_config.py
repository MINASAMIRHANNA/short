import os

from config import load_ai_gatekeeper_config


def test_ai_config_new_env_fields() -> None:
    keys = (
        "AI_LABEL_MAX_PER_MIN",
        "AI_LABEL_LOOKBACK_DAYS",
        "AI_BOOTSTRAP_LABELS_PER_START",
        "AI_MIN_TRAIN_SAMPLES",
        "AI_MIN_POS_SAMPLES",
        "MIN_POS_SAMPLES_BOOTSTRAP",
        "MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS",
        "AI_TRAIN_EVERY_N_NEW_LABELS",
        "BINANCE_FAPI_HTTP_BASE",
        "LABEL_HORIZON_MIN",
        "LABEL_TARGET_PCT",
        "LABEL_MAX_DD_PCT",
        "GK_TRAIN_DIRECTION",
    )
    previous = {k: os.environ.get(k) for k in keys}
    try:
        os.environ["AI_LABEL_MAX_PER_MIN"] = "33"
        os.environ["AI_LABEL_LOOKBACK_DAYS"] = "4"
        os.environ["AI_BOOTSTRAP_LABELS_PER_START"] = "210"
        os.environ["AI_MIN_TRAIN_SAMPLES"] = "220"
        os.environ["AI_MIN_POS_SAMPLES"] = "31"
        os.environ["MIN_POS_SAMPLES_BOOTSTRAP"] = "11"
        os.environ["MIN_POS_SAMPLES_BOOTSTRAP_UNTIL_LABELS"] = "1200"
        os.environ["AI_TRAIN_EVERY_N_NEW_LABELS"] = "190"
        os.environ["BINANCE_FAPI_HTTP_BASE"] = "https://demo-fapi.binance.com"
        os.environ["LABEL_HORIZON_MIN"] = "12"
        os.environ["LABEL_TARGET_PCT"] = "3.2"
        os.environ["LABEL_MAX_DD_PCT"] = "1.1"
        os.environ["GK_TRAIN_DIRECTION"] = "short"
        cfg = load_ai_gatekeeper_config()
        assert cfg.ai_label_max_per_min == 33
        assert cfg.ai_label_lookback_days == 4
        assert cfg.ai_bootstrap_labels_per_start == 210
        assert cfg.ai_train_min_samples == 220
        assert cfg.ai_min_pos_samples == 31
        assert cfg.ai_min_pos_samples_bootstrap == 11
        assert cfg.ai_min_pos_samples_bootstrap_until_labels == 1200
        assert cfg.ai_train_every_n_new_labels == 190
        assert cfg.binance_fapi_http_base == "https://demo-fapi.binance.com"
        assert cfg.label_horizon_min == 12
        assert cfg.label_target_pct == 3.2
        assert cfg.label_max_dd_pct == 1.1
        assert cfg.gk_train_direction == "short"
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
