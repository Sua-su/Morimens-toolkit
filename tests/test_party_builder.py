from app.deck_parser import Deck, Slot
from app.party_builder import Rules, conflicting_names, conflicts, find_combinations, internal_duplicates
from app.reference import norm


def deck(name, awakers, wheels=(), key=None, covenants=()):
    slots = [Slot(a, list(wheels) if i == 0 else [], list(covenants) if i == 0 else [])
             for i, a in enumerate(awakers)]
    return Deck(name=name, slots=slots, key=key)


DECKS = [
    deck("A", ["툴루", "미리암"], ["거인의 검"], "쥐의 지혜", ["재진화"]),
    deck("B", ["탄망·머피", "신왕·툴루"], ["거인의 검"], "다른 열쇠"),
    deck("C", ["라미아", "카시아"], ["재진화"], "쥐의 지혜", ["재진화"]),
    deck("D", ["툴루", "엘리"], [], "세번째 열쇠"),
]
RAMONA = (frozenset({norm("라모나"), norm("회귀 · 라모나")}),)


def test_conflicts_detected():
    c = conflicts(DECKS[:3])
    assert c[("명륜", "거인의검")] == [0, 1]
    assert c[("은열쇠", "쥐의지혜")] == [0, 2]
    assert ("계약", "재진화") not in c  # 계약은 기본적으로 검사 안 함


def test_rules_toggle():
    assert conflicts(DECKS[:3], Rules(wheels=False, keys=False)) == {}
    assert conflicts(DECKS[:3], Rules(covenants=True))[("계약", "재진화")] == [0, 2]


def test_spacing_is_ignored():
    a = deck("X", ["탄망 · 머피"])
    b = deck("Y", ["탄망·머피"])
    assert conflicts([a, b])
    assert conflicting_names([a, b]) == {"탄망 · 머피", "탄망·머피"}


def test_ramona_exclusive():
    a = deck("X", ["라모나"])
    b = deck("Y", ["회귀·라모나"])
    assert conflicts([a, b], Rules(exclusive_groups=RAMONA))
    assert not conflicts([a, b])
    both = deck("Z", ["라모나", "회귀 · 라모나"])
    assert internal_duplicates(both, Rules(exclusive_groups=RAMONA))


def test_find_combinations():
    combos = find_combinations(DECKS, 2)
    assert [1, 2] in combos and [1, 3] in combos and [2, 3] in combos
    assert [0, 1] not in combos and [0, 3] not in combos
    assert find_combinations(DECKS, 4) == []
