import json

from app import config, reference_sync
from app.config import SEASON_PATH
from app.reference import Reference, load_season
from app.reference_sync import map_images
from app.ui.season_map import layout_nodes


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


def test_bundled_season_map_images():
    season = load_season(config.resource_path("data/season.json"))
    assert all(w["map"] for w in season["waves"])
    # 맵에 쓰이는 노드·바닥 이미지는 모두 번들에 들어 있어야 한다
    for name in map_images(season) | {"tile-stone"}:
        assert config.map_image(name).exists(), name


def test_map_image_prefers_user_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert config.map_image("node-boss") == config.resource_path("data/map/node-boss.webp")
    user_copy = config.user_dir() / "map" / "node-boss.webp"
    user_copy.parent.mkdir()
    user_copy.write_bytes(b"x")
    assert config.map_image("node-boss") == user_copy


def test_fetch_maps_matches_period(monkeypatch):
    files = {
        "dzone_maps_season74.json": {"period": 74, "waves": [{"wave": 1, "mapId": 1, "nodes": [
            {"row": 2, "column": 3, "nodeId": 9, "kind": "combat", "label": "전투", "icon": "combat", "battleId": 5},
            {"row": 3, "column": 3, "nodeId": None, "kind": "normal", "label": "일반 노드", "icon": None},
        ]}]},
        "dzone_maps.json": {"period": 73, "waves": []},
    }

    def fake_fetch(name):
        if name not in files:
            raise OSError(name)
        return files[name]

    monkeypatch.setattr(reference_sync, "fetch", fake_fetch)
    maps = reference_sync.fetch_maps(74)
    assert maps[1][0] == {"row": 2, "column": 3, "kind": "combat", "label": "전투", "icon": "combat", "battleId": 5}
    assert maps[1][1] == {"row": 3, "column": 3, "kind": "normal", "label": "일반 노드"}
    assert reference_sync.fetch_maps(75) == {}  # 해당 기수 지도가 없고 기본 파일은 다른 기수


def test_layout_nodes():
    nodes = [
        {"row": 2, "column": 3, "kind": "start"},
        {"row": 3, "column": 3, "kind": "combat"},
        {"row": 4, "column": 2, "kind": "normal"},
    ]
    placed = {(n["row"], n["column"]): (n["x"], n["y"]) for n in layout_nodes(nodes)}
    # 짝수 행은 반 칸 오른쪽으로 밀린다
    assert placed == {(2, 3): (1.0, 0), (3, 3): (0.5, 1), (4, 2): (0.0, 2)}
    # 시작 노드 없이 전투가 하나뿐이면 그 전투만 보인다
    solo = layout_nodes([{"row": 3, "column": 7, "kind": "combat"}, {"row": 4, "column": 3, "kind": "normal"}])
    assert [(n["x"], n["y"]) for n in solo] == [(0, 0)]
    assert layout_nodes([]) == []
