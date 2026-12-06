import json

from app import config
from app.config import SEASON_PATH
from app.reference import Reference, load_season


def test_data_file_prefers_user_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert config.data_file("reference.json") == config.resource_path("data/reference.json")
    user_copy = config.user_dir() / "reference.json"
    user_copy.write_text(json.dumps({"awakers": [{"name": "테스트", "pool": "상시", "grade": "SSR",
                                                  "in_standard": True}]}), encoding="utf-8")
    assert config.data_file("reference.json") == user_copy
    ref = Reference.load(user_copy)
    assert ref.pool_of("테스트") == "상시" and ref.standard_ssr_count == 1


def test_bundled_reference_pools():
    ref = Reference.load(config.resource_path("data/reference.json"))
    assert ref.pool_of("툴루") == "한정"
    assert ref.pool_of("노틸라") == "상시"
    assert ref.pool_of("회귀 · 라모나") == "한정"  # 상시·한정 양쪽 → 한정
    assert ref.standard_ssr_count == 24


def test_bundled_season():
    season = load_season(config.resource_path("data/season.json"))
    assert season["period"] and len(season["waves"]) == 5
    assert season["waves"][0]["bosses"] and season["waves"][0]["awakers"]
    assert load_season(SEASON_PATH.parent / "does-not-exist.json") == {}
