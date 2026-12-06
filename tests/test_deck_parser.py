import pytest

from app.config import REFERENCE_PATH
from app.deck_parser import DeckParseError, format_deck, parse_deck
from app.reference import Reference

SAMPLE = """조사 작전——편성 파티 공유
수호자: <#90f><#90f>Su(100552394) 파티 이름: 파티2

탄망·머피, 어둠 속의 안식, 거인의 검, 약재의 꿈
툴루, 산호 여인의 죽음, 다음 비 오는 날, 기계장치의 신
미리암, 신앙의 힘, 벚꽃 아래의 미혹, 묘지의 속삭임
신왕·툴루, 잠들지 않는 소망, 신왕의 찬송가, 재진화
쥐의 지혜

@@Gdwxtyn1AzkxKyXzhBokDmc@@"""

REF = Reference.load(REFERENCE_PATH)


@pytest.mark.parametrize("covenants", [None, REF.covenants])
def test_parse_sample(covenants):
    d = parse_deck(SAMPLE, covenants)
    assert d.name == "파티2"
    assert d.keeper == "Su(100552394)"
    assert d.keeper_uid == "100552394"
    assert d.awakers == ["탄망·머피", "툴루", "미리암", "신왕·툴루"]
    assert d.slots[1].wheels == ["산호 여인의 죽음", "다음 비 오는 날"]
    assert d.covenants == ["약재의 꿈", "기계장치의 신", "묘지의 속삭임", "재진화"]
    assert d.key == "쥐의 지혜"
    assert d.share_code == "Gdwxtyn1AzkxKyXzhBokDmc"


def test_roundtrip_is_identical():
    assert format_deck(parse_deck(SAMPLE, REF.covenants)) == SAMPLE


def test_two_covenants_and_missing_wheel():
    d = parse_deck("툴루, 어둠 속의 안식, 약재의 꿈、재진화", REF.covenants)
    assert d.slots[0].wheels == ["어둠 속의 안식"]
    assert d.slots[0].covenants == ["약재의 꿈", "재진화"]
    assert format_deck(d).splitlines()[3] == "툴루, 어둠 속의 안식, 약재의 꿈、재진화"


def test_sample_names_exist_in_reference():
    assert REF.unknown_names(parse_deck(SAMPLE, REF.covenants)) == []
    assert REF.realm_of("탄망·머피") == "심해"


def test_crlf_and_no_key():
    text = SAMPLE.replace("쥐의 지혜\n", "").replace("\n", "\r\n")
    d = parse_deck(text)
    assert d.key is None and len(d.slots) == 4


def test_errors():
    with pytest.raises(DeckParseError):
        parse_deck("")
    with pytest.raises(DeckParseError):
        parse_deck("A, B\n열쇠1\n열쇠2")
