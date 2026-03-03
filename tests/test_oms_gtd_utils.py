from datetime import datetime
from datetime import timezone

from oms.gtd_utils import compute_gtd_expiry_plan


def test_compute_gtd_expiry_plan_clamps_short_ttl() -> None:
    now = datetime(2026, 2, 25, 12, 0, 0, 250000, tzinfo=timezone.utc)
    plan = compute_gtd_expiry_plan(now_utc=now, ttl_sec=60, gtd_min_ahead_sec=610)
    assert plan.delta_sec >= 610.0
    assert plan.effective_expiry_utc >= plan.min_required_expiry_utc
    assert plan.clamped_by_min_window is True


def test_compute_gtd_expiry_plan_respects_large_ttl() -> None:
    now = datetime(2026, 2, 25, 12, 0, 0, tzinfo=timezone.utc)
    plan = compute_gtd_expiry_plan(now_utc=now, ttl_sec=1800, gtd_min_ahead_sec=610)
    assert plan.delta_sec >= 1800.0
    assert plan.clamped_by_min_window is False


def test_compute_gtd_expiry_plan_enforces_floor_when_config_too_low() -> None:
    now = datetime(2026, 2, 25, 12, 0, 0, tzinfo=timezone.utc)
    plan = compute_gtd_expiry_plan(now_utc=now, ttl_sec=10, gtd_min_ahead_sec=1)
    assert plan.delta_sec >= 605.0
