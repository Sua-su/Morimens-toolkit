from datetime import date, timedelta

from app.income import Income, date_for_pulls, pulls_on, resources_on

TODAY = date(2026, 12, 6)  # 일요일
COST = 200


def test_no_income_keeps_resources():
    assert resources_on(date(2027, 1, 1), TODAY, 1000, 2, Income()) == (1000, 2)
    assert date_for_pulls(5, TODAY, 1000, 0, Income(), COST) == TODAY
    assert date_for_pulls(6, TODAY, 1000, 0, Income(), COST) is None


def test_daily_weekly_monthly_boundaries():
    inc = Income(daily_stones=100, weekly_stones=1000, monthly_stones=3000, monthly_tickets=5)
    # 다음 날(월요일): 일일 1회 + 주간 1회, 아직 월초 아님
    assert resources_on(TODAY + timedelta(days=1), TODAY, 0, 0, inc) == (1100, 0)
    # 2027-01-01(금): 26일, 월요일 4번(12/7,14,21,28), 월초 1번
    assert resources_on(date(2027, 1, 1), TODAY, 0, 0, inc) == (26 * 100 + 4 * 1000 + 3000, 5)
    # 오늘 이전 날짜는 변화 없음
    assert resources_on(TODAY, TODAY, 50, 1, inc) == (50, 1)


def test_pulls_and_date_search():
    inc = Income(daily_stones=200)
    assert pulls_on(TODAY + timedelta(days=10), TODAY, 0, 3, inc, COST) == 13
    assert date_for_pulls(13, TODAY, 0, 3, inc, COST) == TODAY + timedelta(days=10)
    assert date_for_pulls(1e9, TODAY, 0, 0, inc, COST) is None  # 3년 안에 불가능
