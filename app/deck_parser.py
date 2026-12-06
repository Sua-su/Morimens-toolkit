"""인게임 '편성 파티 공유' 텍스트 파서/포맷터.

예시:
    조사 작전——편성 파티 공유
    수호자: <#90f><#90f>Su(100552394) 파티 이름: 파티2

    탄망·머피, 어둠 속의 안식, 거인의 검, 약재의 꿈     ← 각성체, 명륜, 명륜, 비밀계약
    ...                                                  (계약이 둘이면 '、'로 구분)
    쥐의 지혜

    @@Gdwxtyn1AzkxKyXzhBokDmc@@
"""
import re
from dataclasses import dataclass, field

DEFAULT_TITLE = "조사 작전——편성 파티 공유"
COVENANT_SEP = "、"
WHEELS_PER_SLOT = 2

_TAG_RE = re.compile(r"<[^<>]*>")
_HEADER_RE = re.compile(r"^수호자\s*:\s*(?P<keeper>.*?)\s*파티 이름\s*:\s*(?P<name>.*)$")
_CODE_RE = re.compile(r"@@(?P<code>[^@\s]+)@@")
_UID_RE = re.compile(r"\((\d+)\)\s*$")


class DeckParseError(ValueError):
    pass


@dataclass
class Slot:
    awaker: str
    wheels: list[str] = field(default_factory=list)
    covenants: list[str] = field(default_factory=list)


@dataclass
class Deck:
    name: str
    slots: list[Slot]
    key: str | None = None
    keeper_raw: str = ""
    share_code: str | None = None
    title: str = DEFAULT_TITLE
    id: int | None = None

    @property
    def keeper(self) -> str:
        return strip_tags(self.keeper_raw)

    @property
    def keeper_uid(self) -> str | None:
        m = _UID_RE.search(self.keeper)
        return m.group(1) if m else None

    @property
    def awakers(self) -> list[str]:
        return [s.awaker for s in self.slots]

    @property
    def wheels(self) -> list[str]:
        return [w for s in self.slots for w in s.wheels]

    @property
    def covenants(self) -> list[str]:
        return [c for s in self.slots for c in s.covenants]


def strip_tags(text: str) -> str:
    return _TAG_RE.sub("", text).strip()


def _split_slot(parts: list[str], covenant_names: set[str] | None) -> Slot:
    """각성체 뒤 항목을 명륜/계약으로 나눈다.

    covenant_names(공백 제거된 계약명 집합)가 있으면 이름으로 판별하고,
    없으면 명륜 2장 뒤의 항목을 계약으로 본다.
    """
    wheels, covenants = [], []
    for pos, part in enumerate(parts[1:]):
        pieces = [p.strip() for p in part.split(COVENANT_SEP) if p.strip()]
        if covenant_names:
            is_cov = all(re.sub(r"\s+", "", p) in covenant_names for p in pieces)
        else:
            is_cov = pos >= WHEELS_PER_SLOT or len(pieces) > 1
        if is_cov:
            covenants += pieces
        else:
            wheels.append(part)
    return Slot(awaker=parts[0], wheels=wheels, covenants=covenants)


def parse_deck(text: str, covenant_names: set[str] | None = None) -> Deck:
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").split("\n")]
    title = DEFAULT_TITLE
    keeper_raw = ""
    name = ""
    share_code = None
    slots: list[Slot] = []
    key = None

    for i, line in enumerate(lines, start=1):
        if not line:
            continue
        if m := _CODE_RE.search(line):
            share_code = m.group("code")
            continue
        if m := _HEADER_RE.match(line):
            keeper_raw = m.group("keeper")
            name = strip_tags(m.group("name"))
            continue
        if "편성 파티 공유" in line:
            title = line
            continue
        if "," in line:
            parts = [p.strip() for p in line.split(",")]
            if not parts[0] or any(not p for p in parts):
                raise DeckParseError(f"{i}번째 줄: 빈 항목이 있습니다 → {line!r}")
            if key is not None:
                raise DeckParseError(f"{i}번째 줄: 은열쇠 뒤에 각성체 줄이 올 수 없습니다 → {line!r}")
            slots.append(_split_slot(parts, covenant_names))
            continue
        if not slots:
            # 각성체 줄 이전의 쉼표 없는 줄은 각성체 단독(명륜 없음)으로 간주
            slots.append(Slot(awaker=line))
            continue
        if key is not None:
            raise DeckParseError(f"{i}번째 줄: 은열쇠가 두 개 이상입니다 → {line!r}")
        key = line

    if not slots:
        raise DeckParseError("각성체 줄(\"각성체, 명륜, ...\")을 찾지 못했습니다.")
    return Deck(
        name=name or "이름 없는 파티",
        slots=slots,
        key=key,
        keeper_raw=keeper_raw,
        share_code=share_code,
        title=title,
    )


def format_deck(deck: Deck) -> str:
    out = [deck.title or DEFAULT_TITLE, f"수호자: {deck.keeper_raw} 파티 이름: {deck.name}", ""]
    for s in deck.slots:
        items = [s.awaker, *s.wheels]
        if s.covenants:
            items.append(COVENANT_SEP.join(s.covenants))
        out.append(", ".join(items))
    if deck.key:
        out.append(deck.key)
    if deck.share_code:
        out += ["", f"@@{deck.share_code}@@"]
    return "\n".join(out)


def format_decks(decks: list[Deck]) -> str:
    return "\n\n".join(format_deck(d) for d in decks)
