"""Morimens.Info.kr 저장소에서 참조 데이터를 받아 앱이 쓰는 작은 JSON으로 정리한다.

데이터 출처: Morimens.Info.kr 기여자 (CC BY-NC-SA 4.0)
https://github.com/Morimenz-kr/Morimens.Info.kr
"""
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = "https://raw.githubusercontent.com/Morimenz-kr/Morimens.Info.kr/main/"
BASE = REPO + "data/"
MAP_IMAGE_BASE = REPO + "images/dzone/map/"
SOURCE = "Morimens.Info.kr 기여자 (CC BY-NC-SA 4.0) https://github.com/Morimenz-kr/Morimens.Info.kr"
REALMS = {"chaos": "혼돈", "aequor": "심해", "caro": "혈육", "ultra": "초차원"}
LIMITED_POOLS = ("forgotten", "celestial")
TOP_AWAKERS = 10
TOP_PARTIES = 5


def fetch(name: str):
    with urllib.request.urlopen(BASE + name, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def build_reference() -> dict:
    manifest = fetch("character_manifest.json")
    rules = fetch("party_builder_rules.json")
    pools = fetch("gachatype.json")
    limited = {i for p in LIMITED_POOLS for i in pools.get(p, [])}
    standard = set(pools.get("standard", []))
    by_id = {c["id"]: c for c in manifest}
    return {
        "_source": SOURCE,
        "awakers": [
            {
                "id": c["id"],
                "name": c["name"],
                "aliases": sorted(set(c.get("name_aliases", [])) - {c["name"]}),
                "realm": REALMS.get(c.get("relems"), c.get("relems")),
                "grade": c.get("grade", "").upper(),
                "pool": "한정" if c["id"] in limited else "상시",
                "in_standard": c["id"] in standard,  # 상시 뽑기에서도 나오는지 (상시 SSR 풀 크기 계산용)
            }
            for c in manifest
        ],
        "wheels": [
            {"name": w["korean_name"], "grade": w.get("grade", ""), "exclusive": bool(w.get("owner_character_ids"))}
            for w in fetch("wheel_list.json")
        ],
        "keys": [{"name": k["korean_name"]} for k in fetch("silverkey_list.json")],
        "covenants": [{"name": c["korean_name"]} for c in fetch("covenant_list.json")],
        "exclusive_groups": [
            [by_id[i]["name"] for i in group if i in by_id] for group in rules.get("exclusive_groups", [])
        ],
    }


def fetch_maps(period) -> dict[int, list[dict]]:
    """웨이브별 맵 노드 배치(육각 격자 행·열). 해당 기수 지도가 없으면 빈 dict."""
    for name in (f"dzone_maps_season{period}.json", "dzone_maps.json"):
        try:
            data = fetch(name)
        except (OSError, ValueError):
            continue
        if data.get("period") != period:
            continue
        return {
            w["wave"]: [
                {k: n[k] for k in ("row", "column", "kind", "label", "icon", "texture", "battleId") if n.get(k) is not None}
                for n in w.get("nodes", [])
            ]
            for w in data.get("waves", [])
        }
    return {}


def map_images(season: dict) -> set[str]:
    """맵을 그리는 데 필요한 이미지 이름(확장자 제외)."""
    names = set()
    for w in season.get("waves", []):
        for n in w.get("map", []):
            if n.get("icon"):
                names.add(f"node-{n['icon']}")
            if n.get("texture"):
                names.add(f"tile-{n['texture']}")
    return names


def sync_map_images(season: dict, dest: Path, bundled: Path) -> int:
    """번들에도 dest에도 없는 맵 이미지만 받는다. 받은 개수를 돌려준다."""
    count = 0
    for name in sorted(map_images(season) | {"tile-stone"}):
        file = f"{name}.webp"
        if (bundled / file).exists() or (dest / file).exists():
            continue
        try:
            with urllib.request.urlopen(MAP_IMAGE_BASE + file, timeout=60) as resp:
                body = resp.read()
        except OSError:
            continue  # 이미지 하나 없다고 갱신 전체를 실패시키지 않는다 (맵은 기본 타일로 그려짐)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / file).write_bytes(body)
        count += 1
    return count


def build_season() -> dict:
    """현재 융재금구 기수: 웨이브별 보스·시작 유물·인기 각성체·인기 파티·맵 배치."""
    dzone = fetch("dzone_current.json")
    usage = fetch("dzone_usage_current.json").get("data", {})
    period = dzone.get("period") or usage.get("period")
    maps = fetch_maps(period)

    # 웨이브별로 가장 높은 난이도의 사용 통계를 쓴다
    best: dict[int, dict] = {}
    for stage in usage.get("stages", []):
        wave = stage["wave"]
        if wave not in best or int(stage["difficulty"]) > int(best[wave]["difficulty"]):
            best[wave] = stage

    waves = []
    for w in dzone.get("waves", []):
        stage = best.get(w["wave"], {})
        parties = []
        for p in stage.get("parties", [])[:TOP_PARTIES]:
            parties.append({
                "awakers": [a["name"] for a in p.get("awakeners", [])],
                "count": p.get("count", 0),
                "rate": p.get("rate", 0.0),
            })
        waves.append({
            "wave": w["wave"],
            "bosses": sorted({m["nameKo"] for m in w.get("monsters", []) if m.get("battleTag") == "Boss"}),
            "elites": sorted({m["nameKo"] for m in w.get("monsters", []) if m.get("battleTag") == "Elite"}),
            "relics": [{"name": r.get("nameKo", ""), "desc": r.get("descKo", "")} for r in w.get("initialRelics", [])],
            "difficulty": stage.get("difficulty"),
            "records": stage.get("recordCount", 0),
            "awakers": [
                {"name": a["name"], "rate": a.get("rate", 0.0)}
                for a in stage.get("awakeners", [])[:TOP_AWAKERS]
            ],
            "parties": parties,
            "map": maps.get(w["wave"], []),
        })
    return {
        "_source": SOURCE,
        "period": period,
        "records": usage.get("recordCount", 0),
        "fetched_at": usage.get("since"),
        "waves": waves,
    }


def write_json(data: dict, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def build_codes() -> dict:
    """교환 코드(리딤 코드) 목록: 코드·보상·만료."""
    links = fetch("resource_links.json")
    items = links.get("categories", {}).get("code", {}).get("links", [])
    codes = []
    for x in items:
        code = (x.get("title") or "").strip()
        if not code:
            continue
        codes.append({
            "code": code,
            "reward": x.get("desc", ""),
            "expiry": x.get("expiry"),
            "expiry_at": x.get("expiryAt"),
        })
    return {"_source": SOURCE, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "codes": codes}


def sync_codes(codes_path: Path) -> int:
    data = build_codes()
    write_json(data, codes_path)
    return len(data["codes"])


def sync_all(reference_path: Path, season_path: Path, codes_path: Path | None = None,
             map_dir: Path | None = None, bundled_map_dir: Path | None = None) -> str:
    """참조 데이터·융재(·교환 코드·맵 이미지)를 갱신하고 요약 문자열을 돌려준다."""
    ref = build_reference()
    season = build_season()
    write_json(ref, reference_path)
    write_json(season, season_path)
    if map_dir is not None:
        sync_map_images(season, map_dir, bundled_map_dir or map_dir)
    summary = (f"각성체 {len(ref['awakers'])}, 명륜 {len(ref['wheels'])}, 은열쇠 {len(ref['keys'])}, "
               f"계약 {len(ref['covenants'])} / 융재 {season['period']}기 ({len(season['waves'])}웨이브)")
    if codes_path is not None:
        summary += f" / 교환 코드 {sync_codes(codes_path)}개"
    return summary
