"""교환 코드(리딤 코드) 목록 읽기·만료 판정 (GUI 의존 없음)."""
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
AVAILABLE, NO_EXPIRY, EXPIRED = "사용 가능", "기한 없음", "만료"
STALE_AFTER = timedelta(hours=6)  # 이보다 오래된 목록은 창을 열 때 자동 새로고침


@dataclass(frozen=True)
class Code:
    code: str
    reward: str
    expires: datetime | None  # None = 기한 정보 없음

    def status(self, now: datetime) -> str:
        if self.expires is None:
            return NO_EXPIRY
        return AVAILABLE if now < self.expires else EXPIRED

    def expiry_text(self) -> str:
        return "-" if self.expires is None else f"{self.expires.astimezone(KST):%Y-%m-%d %H:%M}"


def _parse_expiry(expiry: str | None, expiry_at: str | None) -> datetime | None:
    if expiry_at:
        try:
            dt = datetime.fromisoformat(expiry_at)
            return dt if dt.tzinfo else dt.replace(tzinfo=KST)
        except ValueError:
            pass
    if expiry:
        try:
            # 날짜만 있으면 그날 끝(한국 시간)까지로 본다
            return datetime.combine(date.fromisoformat(expiry), time(23, 59), KST)
        except ValueError:
            pass
    return None


def load_codes(path: Path) -> tuple[list[Code], datetime | None]:
    """(코드 목록, 받아온 시각). 파일이 없거나 깨졌으면 ([], None)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], None
    codes = [
        Code(code=c["code"], reward=c.get("reward", ""), expires=_parse_expiry(c.get("expiry"), c.get("expiry_at")))
        for c in data.get("codes", []) if c.get("code")
    ]
    fetched = None
    if data.get("fetched_at"):
        try:
            fetched = datetime.fromisoformat(data["fetched_at"])
        except ValueError:
            pass
    return codes, fetched


def sort_codes(codes: list[Code], now: datetime) -> list[Code]:
    """사용 가능(만료 임박 순) → 기한 없음 → 만료(최근 만료 순)."""
    order = {AVAILABLE: 0, NO_EXPIRY: 1, EXPIRED: 2}

    def key(c: Code):
        st = c.status(now)
        ts = c.expires.timestamp() if c.expires else 0
        return order[st], -ts if st == EXPIRED else ts

    return sorted(codes, key=key)


def is_stale(fetched: datetime | None, now: datetime) -> bool:
    return fetched is None or now - fetched > STALE_AFTER
