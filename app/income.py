"""재화 수입 예측 (GUI 의존 없음).

오늘 이후 날짜까지 받는 돌·가챠권을 더해 몇 뽑을 할 수 있는지 계산한다.
- 일일 수입: 오늘 다음 날부터 하루마다
- 주간 수입: 주간 초기화 요일(기본 월요일)마다
- 월간 수입(월정액 등): 매월 1일마다
"""
from dataclasses import dataclass
from datetime import date, timedelta

MAX_DAYS = 365 * 3


@dataclass(frozen=True)
class Income:
    daily_stones: int = 0
    weekly_stones: int = 0
    monthly_stones: int = 0
    monthly_tickets: int = 0
    weekly_reset: int = 0  # date.weekday(): 0=월요일

    @property
    def empty(self) -> bool:
        return not (self.daily_stones or self.weekly_stones or self.monthly_stones or self.monthly_tickets)


def _count_weekdays(start: date, end: date, weekday: int) -> int:
    """(start, end] 사이에 weekday가 몇 번 있는지."""
    if end <= start:
        return 0
    first = start + timedelta(days=(weekday - start.weekday()) % 7 or 7)
    return 0 if first > end else (end - first).days // 7 + 1


def _count_month_starts(start: date, end: date) -> int:
    """(start, end] 사이에 매월 1일이 몇 번 있는지."""
    if end <= start:
        return 0
    return (end.year - start.year) * 12 + (end.month - start.month)


def resources_on(target: date, today: date, stones: int, tickets: int, income: Income) -> tuple[int, int]:
    """target 날짜에 가지고 있을 (돌, 가챠권)."""
    if target <= today:
        return stones, tickets
    days = (target - today).days
    weeks = _count_weekdays(today, target, income.weekly_reset)
    months = _count_month_starts(today, target)
    return (
        stones + days * income.daily_stones + weeks * income.weekly_stones + months * income.monthly_stones,
        tickets + months * income.monthly_tickets,
    )


def pulls_on(target: date, today: date, stones: int, tickets: int, income: Income, cost: int) -> int:
    s, t = resources_on(target, today, stones, tickets, income)
    return s // cost + t


def date_for_pulls(goal: float, today: date, stones: int, tickets: int, income: Income, cost: int,
                   max_days: int = MAX_DAYS) -> date | None:
    """처음으로 goal 뽑 이상이 되는 날짜. 오늘 이미 되면 today, max_days 안에 안 되면 None."""
    if pulls_on(today, today, stones, tickets, income, cost) >= goal:
        return today
    if income.empty:
        return None
    lo, hi = 1, max_days
    if pulls_on(today + timedelta(days=hi), today, stones, tickets, income, cost) < goal:
        return None
    # 수입은 날짜에 대해 단조 증가 → 이분 탐색
    while lo < hi:
        mid = (lo + hi) // 2
        if pulls_on(today + timedelta(days=mid), today, stones, tickets, income, cost) >= goal:
            hi = mid
        else:
            lo = mid + 1
    return today + timedelta(days=lo)
