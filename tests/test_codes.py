import json
from datetime import datetime, timedelta, timezone

from app import config
from app.codes import AVAILABLE, EXPIRED, KST, NO_EXPIRY, is_stale, load_codes, sort_codes
from app.db import Store

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=KST)


def write(tmp_path, codes, fetched="2026-12-06T03:00:00+00:00"):
    path = tmp_path / "codes.json"
    path.write_text(json.dumps({"fetched_at": fetched, "codes": codes}), encoding="utf-8")
    return path


def test_status_and_expiry_parsing(tmp_path):
    path = write(tmp_path, [
        {"code": "OPEN", "reward": "은심", "expiry": None, "expiry_at": None},
        {"code": "SOON", "reward": "a", "expiry": "2026-12-08", "expiry_at": "2026-12-08T00:58:00+09:00"},
        {"code": "DATEONLY", "reward": "b", "expiry": "2026-12-06", "expiry_at": None},  # 그날 23:59까지
        {"code": "OLD", "reward": "c", "expiry": "2026-11-03", "expiry_at": "2026-11-03T00:59:00+09:00"},
        {"code": "CN", "reward": "d", "expiry": "2026-12-06", "expiry_at": "2026-12-06T10:59:00+08:00"},  # = 11:59 KST
        {"code": "", "reward": "빈 코드는 무시"},
    ])
    codes, fetched = load_codes(path)
    by = {c.code: c for c in codes}
    assert len(codes) == 5 and fetched == datetime(2026, 12, 6, 3, tzinfo=timezone.utc)
    assert by["OPEN"].status(NOW) == NO_EXPIRY
    assert by["SOON"].status(NOW) == AVAILABLE
    assert by["DATEONLY"].status(NOW) == AVAILABLE
    assert by["DATEONLY"].expiry_text() == "2026-12-06 23:59"
    assert by["OLD"].status(NOW) == EXPIRED
    assert by["CN"].status(NOW) == EXPIRED


def test_sort_order(tmp_path):
    path = write(tmp_path, [
        {"code": "OPEN"},
        {"code": "LATER", "expiry_at": "2026-12-20T00:00:00+09:00"},
        {"code": "SOON", "expiry_at": "2026-12-07T00:00:00+09:00"},
        {"code": "OLD1", "expiry_at": "2026-10-01T00:00:00+09:00"},
        {"code": "OLD2", "expiry_at": "2026-11-01T00:00:00+09:00"},
    ])
    codes, _ = load_codes(path)
    # 사용 가능(임박 순) → 기한 없음 → 만료(최근 순)
    assert [c.code for c in sort_codes(codes, NOW)] == ["SOON", "LATER", "OPEN", "OLD2", "OLD1"]


def test_stale_and_missing(tmp_path):
    assert is_stale(None, NOW)
    assert is_stale(NOW - timedelta(hours=7), NOW)
    assert not is_stale(NOW - timedelta(hours=1), NOW)
    assert load_codes(tmp_path / "none.json") == ([], None)


def test_bundled_codes():
    codes, fetched = load_codes(config.resource_path("data/codes.json"))
    assert codes and fetched
    assert all(c.code.strip() == c.code for c in codes)


def test_redeemed_codes(tmp_path):
    s = Store(tmp_path / "a.db")
    s.set_redeemed("CATSGIFT", True)
    s.set_redeemed("CATSGIFT", True)
    s.set_redeemed("SILVERKEY", True)
    s.set_redeemed("SILVERKEY", False)
    assert s.redeemed_codes() == {"CATSGIFT"}
