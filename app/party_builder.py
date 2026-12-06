"""융재용: 여러 파티 간 각성체·명륜·은열쇠(·계약) 중복 검사와 자동 조합."""
from collections import Counter
from dataclasses import dataclass, field

from app.deck_parser import Deck
from app.reference import norm


@dataclass(frozen=True)
class Rules:
    awakers: bool = True
    wheels: bool = True
    keys: bool = True
    covenants: bool = False
    # 같이 쓸 수 없는 각성체 묶음 (예: 라모나 / 회귀·라모나). 공백 제거된 이름 집합.
    exclusive_groups: tuple[frozenset[str], ...] = field(default=())


def _items(deck: Deck, rules: Rules) -> set[tuple[str, str]]:
    """덱이 점유하는 항목. 이름은 공백을 무시하고 비교하며 표시용 원래 이름을 함께 둔다."""
    items: set[tuple[str, str]] = set()
    if rules.awakers:
        for a in deck.awakers:
            group = next((g for g in rules.exclusive_groups if norm(a) in g), None)
            # 배타 그룹 멤버는 그룹 전체를 하나의 항목으로 점유
            items.add(("각성체", "/".join(sorted(group)) if group else norm(a)))
    if rules.wheels:
        items |= {("명륜", norm(w)) for w in deck.wheels}
    if rules.covenants:
        items |= {("계약", norm(c)) for c in deck.covenants}
    if rules.keys and deck.key:
        items.add(("은열쇠", norm(deck.key)))
    return items


def conflicts(decks: list[Deck], rules: Rules = Rules()) -> dict[tuple[str, str], list[int]]:
    """두 개 이상의 파티에서 쓰인 항목 → 그 파티 인덱스 목록."""
    where: dict[tuple[str, str], list[int]] = {}
    for idx, deck in enumerate(decks):
        for item in _items(deck, rules):
            where.setdefault(item, []).append(idx)
    return {item: idxs for item, idxs in where.items() if len(idxs) > 1}


def conflicting_names(decks: list[Deck], rules: Rules = Rules()) -> set[str]:
    """중복 표시(하이라이트)용: 충돌 항목에 해당하는 원래 이름들."""
    keys = {name for _, name in conflicts(decks, rules)}
    out = set()
    for d in decks:
        for a in d.awakers:
            if norm(a) in keys or any(norm(a) in k.split("/") for k in keys):
                out.add(a)
        out |= {x for x in [*d.wheels, *d.covenants, d.key or ""] if x and norm(x) in keys}
    return out


def internal_duplicates(deck: Deck, rules: Rules = Rules()) -> list[str]:
    """한 파티 안에서 중복된 각성체/명륜, 배타 각성체 동시 편성."""
    dup = [f"각성체 {a}" for a, n in Counter(map(norm, deck.awakers)).items() if n > 1]
    dup += [f"명륜 {w}" for w, n in Counter(map(norm, deck.wheels)).items() if n > 1]
    names = set(map(norm, deck.awakers))
    dup += [f"같이 편성 불가: {' / '.join(sorted(g & names))}"
            for g in rules.exclusive_groups if len(g & names) > 1]
    return dup


def find_combinations(
    decks: list[Deck], n: int, rules: Rules = Rules(), limit: int = 200
) -> list[list[int]]:
    """서로 겹치지 않는 n개 파티 조합(덱 인덱스)을 최대 limit개 찾는다."""
    item_sets = [_items(d, rules) for d in decks]
    results: list[list[int]] = []

    def backtrack(start: int, chosen: list[int], used: set) -> bool:
        if len(chosen) == n:
            results.append(chosen.copy())
            return len(results) >= limit
        for i in range(start, len(decks)):
            if len(decks) - i < n - len(chosen):
                break
            if item_sets[i] & used:
                continue
            chosen.append(i)
            if backtrack(i + 1, chosen, used | item_sets[i]):
                return True
            chosen.pop()
        return False

    if n > 0:
        backtrack(0, [], set())
    return results
