from app.config import MAX_BREAKTHROUGH, REFERENCE_PATH
from app.db import NOT_OWNED, Store, copies_needed, plans_to_text
from app.reference import Reference


def make_store():
    return Store(":memory:", Reference.load(REFERENCE_PATH))


def test_catalog_includes_reference_and_custom():
    s = make_store()
    names = {x["name"] for x in s.catalog("awaker")}
    assert "툴루" in names and len(names) >= 60
    s.add_custom_item("awaker", "신캐릭", realm="혼돈")
    custom = [x for x in s.catalog("awaker") if x["custom"]]
    assert custom == [{"name": "신캐릭", "realm": "혼돈", "grade": "", "pool": "한정",
                       "exclusive": False, "custom": True}]
    assert any(x["name"] == "영혼의 탄생" for x in s.catalog("wheel"))


def test_copies_needed_counts_name_card():
    # 명함 포함 16장 = 미보유 → 15돌
    assert copies_needed(NOT_OWNED, MAX_BREAKTHROUGH) == 16
    assert copies_needed(NOT_OWNED, 0) == 1
    assert copies_needed(2, 5) == 3
    assert copies_needed(5, 3) == 0


def test_plans_roundtrip_and_text():
    s = make_store()
    s.add_plan("awaker", "툴루")
    s.add_plan("wheel", "영혼의 탄생")
    s.add_plan("awaker", "툴루")  # 중복 추가 무시
    assert s.plans()[0]["current"] == NOT_OWNED  # 새로 추가하면 미보유
    s.update_plan("awaker", "툴루", current=1, target=3, memo="픽업 때")
    s.update_plan("wheel", "영혼의 탄생", target=1)
    plans = s.plans()
    assert [p["name"] for p in plans] == ["툴루", "영혼의 탄생"]
    s.save_note("자유 메모")
    assert plans_to_text(plans, s.note()) == (
        "[캐릭터]\n- 툴루: 1돌 → 3돌 (필요 2장) / 픽업 때\n\n"
        "[명륜]\n- 영혼의 탄생: 미보유 → 1돌 (필요 2장)\n\n"
        "[메모]\n자유 메모"
    )
    info = {("awaker", "툴루"): {"avg": 84.0, "eta": "예상 지금 가능"},
            ("wheel", "영혼의 탄생"): {"avg": 70.0, "eta": None}}
    assert plans_to_text(plans, row_info=info) == (
        "[캐릭터]\n- 툴루: 1돌 → 3돌 (필요 2장, 평균 84뽑, 예상 지금 가능) / 픽업 때\n\n"
        "[명륜]\n- 영혼의 탄생: 미보유 → 1돌 (필요 2장, 평균 70뽑)\n\n"
        "평균 뽑기 합계: 154뽑"
    )
    s.remove_plan("awaker", "툴루")
    assert [p["name"] for p in s.plans()] == ["영혼의 탄생"]


def test_move_plan():
    s = make_store()
    for name in ("A", "B", "C"):
        s.add_plan("awaker", name)
    s.move_plan("awaker", "C", -1)
    assert [p["name"] for p in s.plans()] == ["A", "C", "B"]
    s.move_plan("awaker", "A", -1)  # 맨 위에서 위로 → 변화 없음
    assert [p["name"] for p in s.plans()] == ["A", "C", "B"]


def test_delete_custom_removes_plan():
    s = make_store()
    s.add_custom_item("wheel", "신명륜", grade="SSR")
    s.add_plan("wheel", "신명륜")
    s.delete_custom_item("wheel", "신명륜")
    assert s.plans() == []


def test_plan_banner_by_pool_and_grade():
    s = make_store()
    assert s.plan_banner("awaker", "툴루") == "limited_char"       # 한정
    assert s.plan_banner("awaker", "노틸라") == "standard_specific"  # 상시 SSR
    sr = next(a["name"] for a in s.reference.awaker_list if a["grade"] == "SR")
    assert s.plan_banner("awaker", sr) is None                      # SR은 계산 제외
    assert s.plan_banner("wheel", "영혼의 탄생") == "limited_wheel"
    s.add_custom_item("awaker", "신상시", pool="상시")
    assert s.plan_banner("awaker", "신상시") == "standard_specific"
    s.add_custom_item("awaker", "신한정")
    assert s.plan_banner("awaker", "신한정") == "limited_char"


def test_reorder_plans():
    s = make_store()
    for name in ("A", "B", "C"):
        s.add_plan("awaker", name)
    s.reorder_plans([("awaker", "C"), ("awaker", "A"), ("awaker", "B")])
    assert [p["name"] for p in s.plans()] == ["C", "A", "B"]
