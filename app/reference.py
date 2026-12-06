"""참조 데이터(reference.json, season.json). app/reference_sync.py로 갱신한다."""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_WS_RE = re.compile(r"\s+")


def norm(name: str) -> str:
    """'탄망 · 머피'와 '탄망·머피'처럼 공백만 다른 이름을 같게 본다."""
    return _WS_RE.sub("", name)


@dataclass
class Reference:
    realms: dict[str, str] = field(default_factory=dict)          # norm(각성체) → 영역
    awaker_names: dict[str, str] = field(default_factory=dict)    # norm(이름/별칭) → 대표 이름
    wheels: set[str] = field(default_factory=set)
    keys: set[str] = field(default_factory=set)
    covenants: set[str] = field(default_factory=set)
    exclusive_groups: list[set[str]] = field(default_factory=list)
    awaker_list: list[dict] = field(default_factory=list)  # {name, realm, grade, pool}
    wheel_list: list[dict] = field(default_factory=list)   # {name, grade, exclusive}
    pools: dict[str, str] = field(default_factory=dict)    # norm(각성체) → "한정" | "상시"
    grades: dict[str, str] = field(default_factory=dict)   # norm(각성체) → SSR/SR/UR
    standard_ssr_count: int = 0

    @classmethod
    def load(cls, path: Path) -> "Reference":
        if not Path(path).exists():
            return cls()
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        ref = cls()
        for a in data.get("awakers", []):
            for n in [a["name"], *a.get("aliases", [])]:
                ref.awaker_names[norm(n)] = a["name"]
                if a.get("realm"):
                    ref.realms[norm(n)] = a["realm"]
        ref.wheels = {norm(w["name"]) for w in data.get("wheels", [])}
        ref.keys = {norm(k["name"]) for k in data.get("keys", [])}
        ref.covenants = {norm(c["name"]) for c in data.get("covenants", [])}
        ref.exclusive_groups = [{norm(n) for n in g} for g in data.get("exclusive_groups", [])]
        ref.awaker_list = [
            {"name": a["name"], "realm": a.get("realm") or "", "grade": a.get("grade", ""),
             "pool": a.get("pool", "")}
            for a in data.get("awakers", [])
        ]
        for a in data.get("awakers", []):
            for n in [a["name"], *a.get("aliases", [])]:
                ref.pools[norm(n)] = a.get("pool", "")
                ref.grades[norm(n)] = a.get("grade", "")
        ref.standard_ssr_count = sum(
            1 for a in data.get("awakers", []) if a.get("in_standard") and a.get("grade") == "SSR")
        ref.wheel_list = [
            {"name": w["name"], "grade": w.get("grade", ""), "exclusive": bool(w.get("exclusive"))}
            for w in data.get("wheels", [])
        ]
        return ref

    def pool_of(self, awaker: str) -> str:
        return self.pools.get(norm(awaker), "")

    def grade_of(self, awaker: str) -> str:
        return self.grades.get(norm(awaker), "")

    def canonical(self, awaker: str) -> str:
        return self.awaker_names.get(norm(awaker), awaker)

    def realm_of(self, awaker: str) -> str | None:
        return self.realms.get(norm(awaker))

    def unknown_names(self, deck) -> list[str]:
        """참조 데이터에 없는 이름(오타·신규 캐릭터 확인용)."""
        if not self.awaker_names:
            return []
        out = [f"각성체 {a}" for a in deck.awakers if norm(a) not in self.awaker_names]
        out += [f"명륜 {w}" for w in deck.wheels if norm(w) not in self.wheels]
        out += [f"계약 {c}" for c in deck.covenants if norm(c) not in self.covenants]
        if deck.key and norm(deck.key) not in self.keys:
            out.append(f"은열쇠 {deck.key}")
        return out


def load_season(path: Path) -> dict:
    """현재 융재금구 기수 정보. 없으면 빈 dict."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
