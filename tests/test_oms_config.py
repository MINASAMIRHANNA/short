import os

from oms.config import _parse_allowlist
from oms.config import load_oms_config
from oms.config import sanitize_strategy_id


def test_sanitize_strategy_id_always_contains_hyphen() -> None:
    cases = [
        "PHF001",
        "PHF_001",
        "PHF-001-OMS",
        "phf001",
        "  custom  ",
        "",
    ]
    for raw in cases:
        value = sanitize_strategy_id(raw)
        assert value
        assert "-" in value


def test_sanitize_strategy_id_pattern_conversion() -> None:
    assert sanitize_strategy_id("PHF001") == "PHF-001-OMS"
    assert sanitize_strategy_id("PHF_001") == "PHF-001-OMS"


def test_parse_allowlist_empty_means_allow_all() -> None:
    assert _parse_allowlist("") is None
    assert _parse_allowlist("   ") is None
    assert _parse_allowlist("*") is None
    assert _parse_allowlist("BTCUSDT,*") is None


def test_parse_allowlist_csv_symbols() -> None:
    assert _parse_allowlist("btcusdt,ETHUSDT") == {"BTCUSDT", "ETHUSDT"}


def test_load_oms_config_gtd_env() -> None:
    previous = {k: os.environ.get(k) for k in ("OMS_USE_GTD", "OMS_GTD_MIN_AHEAD_SEC", "OMS_TTL_SEC")}
    try:
        os.environ["OMS_USE_GTD"] = "1"
        os.environ["OMS_GTD_MIN_AHEAD_SEC"] = "620"
        os.environ["OMS_TTL_SEC"] = "45"
        cfg = load_oms_config()
        assert cfg.use_gtd is True
        assert cfg.gtd_min_ahead_sec == 620
        assert cfg.oms_ttl_sec == 45
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
