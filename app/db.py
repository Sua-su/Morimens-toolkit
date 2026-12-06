"""SQLite 저장소. 덱 저장 시 처음 보는 각성체/명륜/은열쇠는 자동 등록된다."""
import sqlite3
from collections import Counter
from pathlib import Path

from app.deck_parser import Deck, Slot
from app.reference import Reference

SCHEMA = """
CREATE TABLE IF NOT EXISTS awakers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    realm TEXT
);
CREATE TABLE IF NOT EXISTS wheels (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS covenants (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS keys (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS decks (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    title TEXT,
    keeper_raw TEXT,
    share_code TEXT,
    key_id INTEGER REFERENCES keys(id),
    raw_text TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS deck_slots (
    deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    slot INTEGER NOT NULL,
    awaker_id INTEGER NOT NULL REFERENCES awakers(id),
    PRIMARY KEY (deck_id, slot)
);
CREATE TABLE IF NOT EXISTS deck_slot_wheels (
    deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    slot INTEGER NOT NULL,
    pos INTEGER NOT NULL,
    wheel_id INTEGER NOT NULL REFERENCES wheels(id),
    PRIMARY KEY (deck_id, slot, pos)
);
CREATE TABLE IF NOT EXISTS deck_slot_covenants (
    deck_id INTEGER NOT NULL REFERENCES decks(id) ON DELETE CASCADE,
    slot INTEGER NOT NULL,
    pos INTEGER NOT NULL,
    covenant_id INTEGER NOT NULL REFERENCES covenants(id),
    PRIMARY KEY (deck_id, slot, pos)
);
-- 육성 메모: 참조 데이터에 없는 직접 추가 항목
CREATE TABLE IF NOT EXISTS custom_items (
    kind TEXT NOT NULL,          -- 'awaker' | 'wheel'
    name TEXT NOT NULL,
    realm TEXT,
    grade TEXT,
    PRIMARY KEY (kind, name)
);
-- 육성 메모: 선택한 캐릭터/명륜의 현재·목표 돌파
CREATE TABLE IF NOT EXISTS plans (
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    current INTEGER NOT NULL DEFAULT 0,
    target INTEGER NOT NULL DEFAULT 0,
    memo TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (kind, name)
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    text TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
-- 이미 입력한 교환 코드
CREATE TABLE IF NOT EXISTS redeemed_codes (
    code TEXT PRIMARY KEY,
    ts TEXT DEFAULT CURRENT_TIMESTAMP
);
-- 가챠 탭 뽑기 기록 (천장 자동 갱신·되돌리기용)
CREATE TABLE IF NOT EXISTS pull_log (
    id INTEGER PRIMARY KEY,
    ts TEXT DEFAULT CURRENT_TIMESTAMP,
    banner TEXT NOT NULL,
    result TEXT NOT NULL,        -- 'miss' | 'pickup' | 'lose'
    count INTEGER NOT NULL DEFAULT 1,
    prev_pity INTEGER NOT NULL,
    prev_losses INTEGER NOT NULL,
    spent_stones INTEGER NOT NULL DEFAULT 0,
    spent_tickets INTEGER NOT NULL DEFAULT 0
);
"""

# 기존 DB에 나중에 추가된 열: (테이블, 열, 정의)
MIGRATIONS = [
    ("custom_items", "pool", "TEXT"),
]
REQUIRED_TABLES = {"decks", "plans", "awakers"}

NOT_OWNED = -1
UNASSIGNED_REALM = "미지정"
KINDS = {"awaker": "캐릭터", "wheel": "명륜"}


class Store:
    def __init__(self, path: Path | str, reference: Reference | None = None):
        self.reference = reference or Reference()
        self.conn = sqlite3.connect(str(path))
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self):
        for table, column, decl in MIGRATIONS:
            cols = {r[1] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")

    def close(self):
        self.conn.close()

    # ---- 백업 / 불러오기 ----
    def backup_to(self, path: Path | str):
        dest = sqlite3.connect(str(path))
        try:
            self.conn.backup(dest)
        finally:
            dest.close()

    @staticmethod
    def is_toolkit_db(path: Path | str) -> bool:
        try:
            src = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True)
            try:
                tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            finally:
                src.close()
        except sqlite3.DatabaseError:
            return False
        return REQUIRED_TABLES <= tables

    def restore_from(self, path: Path | str):
        """백업 파일 내용으로 현재 DB를 통째로 바꾼다."""
        if not self.is_toolkit_db(path):
            raise ValueError("Morimens Toolkit 백업 파일이 아닙니다.")
        src = sqlite3.connect(str(path))
        try:
            src.backup(self.conn)
        finally:
            src.close()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    # ---- 설정 ----
    def get_setting(self, key: str, default: str = "") -> str:
        row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def get_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self.get_setting(key, str(default)))
        except ValueError:
            return default

    def set_setting(self, key: str, value):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (key, str(value)))

    # ---- 교환 코드 ----
    def redeemed_codes(self) -> set[str]:
        return {r[0] for r in self.conn.execute("SELECT code FROM redeemed_codes")}

    def set_redeemed(self, code: str, redeemed: bool):
        with self.conn:
            if redeemed:
                self.conn.execute("INSERT OR IGNORE INTO redeemed_codes(code) VALUES (?)", (code,))
            else:
                self.conn.execute("DELETE FROM redeemed_codes WHERE code = ?", (code,))

    # ---- 뽑기 기록 ----
    def log_pull(self, banner: str, result: str, count: int, prev_pity: int, prev_losses: int,
                 spent_stones: int = 0, spent_tickets: int = 0):
        with self.conn:
            self.conn.execute(
                "INSERT INTO pull_log(banner, result, count, prev_pity, prev_losses, spent_stones, spent_tickets)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (banner, result, count, prev_pity, prev_losses, spent_stones, spent_tickets),
            )

    def clear_pulls(self, banner: str) -> int:
        """해당 배너의 기록을 모두 지우고 지운 개수를 돌려준다."""
        with self.conn:
            return self.conn.execute("DELETE FROM pull_log WHERE banner = ?", (banner,)).rowcount

    def pop_pull(self, banner: str) -> dict | None:
        """해당 배너의 마지막 기록을 지우고 돌려준다 (되돌리기)."""
        row = self.conn.execute(
            "SELECT id, result, count, prev_pity, prev_losses, spent_stones, spent_tickets FROM pull_log"
            " WHERE banner = ? ORDER BY id DESC LIMIT 1", (banner,)
        ).fetchone()
        if not row:
            return None
        with self.conn:
            self.conn.execute("DELETE FROM pull_log WHERE id = ?", (row[0],))
        keys = ("id", "result", "count", "prev_pity", "prev_losses", "spent_stones", "spent_tickets")
        return dict(zip(keys, row))

    def pull_stats(self, banner: str) -> dict:
        total, pickups, losses = self.conn.execute(
            "SELECT COALESCE(SUM(count), 0),"
            " COALESCE(SUM(CASE WHEN result = 'pickup' THEN 1 ELSE 0 END), 0),"
            " COALESCE(SUM(CASE WHEN result = 'lose' THEN 1 ELSE 0 END), 0)"
            " FROM pull_log WHERE banner = ?", (banner,)
        ).fetchone()
        return {"total": total, "pickups": pickups, "losses": losses}

    def _get_or_create(self, table: str, name: str) -> int:
        row = self.conn.execute(f"SELECT id FROM {table} WHERE name = ?", (name,)).fetchone()
        if row:
            return row[0]
        return self.conn.execute(f"INSERT INTO {table}(name) VALUES (?)", (name,)).lastrowid

    def save_deck(self, deck: Deck, raw_text: str = "") -> int:
        with self.conn:
            key_id = self._get_or_create("keys", deck.key) if deck.key else None
            deck_id = self.conn.execute(
                "INSERT INTO decks(name, title, keeper_raw, share_code, key_id, raw_text)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (deck.name, deck.title, deck.keeper_raw, deck.share_code, key_id, raw_text),
            ).lastrowid
            for slot_idx, slot in enumerate(deck.slots):
                aid = self._get_or_create("awakers", slot.awaker)
                self.conn.execute(
                    "INSERT INTO deck_slots(deck_id, slot, awaker_id) VALUES (?, ?, ?)",
                    (deck_id, slot_idx, aid),
                )
                for pos, wheel in enumerate(slot.wheels):
                    wid = self._get_or_create("wheels", wheel)
                    self.conn.execute(
                        "INSERT INTO deck_slot_wheels(deck_id, slot, pos, wheel_id) VALUES (?, ?, ?, ?)",
                        (deck_id, slot_idx, pos, wid),
                    )
                for pos, covenant in enumerate(slot.covenants):
                    cid = self._get_or_create("covenants", covenant)
                    self.conn.execute(
                        "INSERT INTO deck_slot_covenants(deck_id, slot, pos, covenant_id) VALUES (?, ?, ?, ?)",
                        (deck_id, slot_idx, pos, cid),
                    )
        deck.id = deck_id
        return deck_id

    def delete_deck(self, deck_id: int):
        with self.conn:
            self.conn.execute("DELETE FROM decks WHERE id = ?", (deck_id,))

    def rename_deck(self, deck_id: int, name: str):
        with self.conn:
            self.conn.execute("UPDATE decks SET name = ? WHERE id = ?", (name, deck_id))

    def list_decks(self) -> list[Deck]:
        decks = []
        for did, name, title, keeper_raw, code, key in self.conn.execute(
            "SELECT d.id, d.name, d.title, d.keeper_raw, d.share_code, k.name"
            " FROM decks d LEFT JOIN keys k ON k.id = d.key_id ORDER BY d.id"
        ):
            slots = []
            for slot_idx, awaker in self.conn.execute(
                "SELECT s.slot, a.name FROM deck_slots s JOIN awakers a ON a.id = s.awaker_id"
                " WHERE s.deck_id = ? ORDER BY s.slot",
                (did,),
            ).fetchall():
                wheels = [
                    r[0]
                    for r in self.conn.execute(
                        "SELECT w.name FROM deck_slot_wheels sw JOIN wheels w ON w.id = sw.wheel_id"
                        " WHERE sw.deck_id = ? AND sw.slot = ? ORDER BY sw.pos",
                        (did, slot_idx),
                    )
                ]
                covenants = [
                    r[0]
                    for r in self.conn.execute(
                        "SELECT c.name FROM deck_slot_covenants sc JOIN covenants c ON c.id = sc.covenant_id"
                        " WHERE sc.deck_id = ? AND sc.slot = ? ORDER BY sc.pos",
                        (did, slot_idx),
                    )
                ]
                slots.append(Slot(awaker=awaker, wheels=wheels, covenants=covenants))
            decks.append(
                Deck(name=name, slots=slots, key=key, keeper_raw=keeper_raw or "",
                     share_code=code, title=title or "", id=did)
            )
        return decks

    def awaker_overrides(self) -> dict[str, str | None]:
        """덱에 등장한 각성체 → 직접 지정한 영역(없으면 None)."""
        return dict(self.conn.execute("SELECT name, realm FROM awakers ORDER BY name"))

    def awaker_realms(self) -> dict[str, str | None]:
        """덱에 등장한 각성체 → 영역 (직접 지정 > 참조 데이터)."""
        return {
            name: override or self.reference.realm_of(name)
            for name, override in self.awaker_overrides().items()
        }

    def set_realm(self, awaker: str, realm: str | None):
        with self.conn:
            self.conn.execute(
                "UPDATE awakers SET realm = ? WHERE name = ?", (realm or None, awaker)
            )

    def deck_realm(self, deck: Deck, realms: dict[str, str | None] | None = None) -> str:
        """덱의 대표 영역: 각성체 영역 중 가장 많은 것."""
        realms = realms if realms is not None else self.awaker_realms()
        counts = Counter(realms.get(a) for a in deck.awakers if realms.get(a))
        return counts.most_common(1)[0][0] if counts else UNASSIGNED_REALM

    # ---- 육성 메모 ----
    def catalog(self, kind: str) -> list[dict]:
        """참조 데이터 + 직접 추가 항목. dict: name, realm, grade, pool, exclusive, custom."""
        base = self.reference.awaker_list if kind == "awaker" else self.reference.wheel_list
        items = [{"realm": "", "pool": "", "exclusive": False, **x, "custom": False} for x in base]
        known = {x["name"] for x in items}
        for name, realm, grade, pool in self.conn.execute(
            "SELECT name, realm, grade, pool FROM custom_items WHERE kind = ? ORDER BY name", (kind,)
        ):
            if name not in known:
                items.append({"name": name, "realm": realm or "", "grade": grade or "",
                              "pool": pool or ("한정" if kind == "awaker" else ""),
                              "exclusive": False, "custom": True})
        return items

    def custom_info(self, kind: str, name: str) -> dict:
        row = self.conn.execute(
            "SELECT realm, grade, pool FROM custom_items WHERE kind = ? AND name = ?", (kind, name)
        ).fetchone()
        return {"realm": row[0] or "", "grade": row[1] or "", "pool": row[2] or ""} if row else {}

    def plan_info(self, kind: str, name: str) -> dict:
        """스케줄 계산용: pool(한정/상시), grade, realm. 참조 데이터 > 직접 추가 순."""
        if kind == "wheel":
            return {"pool": "명륜", "grade": "", "realm": ""}
        ref = self.reference
        if ref.pool_of(name):
            return {"pool": ref.pool_of(name), "grade": ref.grade_of(name), "realm": ref.realm_of(name) or ""}
        custom = self.custom_info(kind, name)
        return {"pool": custom.get("pool") or "한정", "grade": custom.get("grade", ""),
                "realm": custom.get("realm", "")}

    def plan_banner(self, kind: str, name: str) -> str | None:
        """이 항목을 노릴 배너 키. SR 캐릭터는 계산 제외(None)."""
        if kind == "wheel":
            return "limited_wheel"
        info = self.plan_info(kind, name)
        if info["grade"] == "SR":
            return None
        return "standard_specific" if info["pool"] == "상시" else "limited_char"

    def add_custom_item(self, kind: str, name: str, realm: str = "", grade: str = "", pool: str = ""):
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO custom_items(kind, name, realm, grade, pool) VALUES (?, ?, ?, ?, ?)",
                (kind, name, realm or None, grade or None, pool or None),
            )

    def delete_custom_item(self, kind: str, name: str):
        with self.conn:
            self.conn.execute("DELETE FROM custom_items WHERE kind = ? AND name = ?", (kind, name))
            self.conn.execute("DELETE FROM plans WHERE kind = ? AND name = ?", (kind, name))

    def plans(self) -> list[dict]:
        return [
            {"kind": k, "name": n, "current": c, "target": t, "memo": m}
            for k, n, c, t, m in self.conn.execute(
                "SELECT kind, name, current, target, memo FROM plans ORDER BY position, rowid"
            )
        ]

    def add_plan(self, kind: str, name: str):
        with self.conn:
            pos = self.conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM plans").fetchone()[0]
            self.conn.execute(
                "INSERT OR IGNORE INTO plans(kind, name, current, position) VALUES (?, ?, ?, ?)",
                (kind, name, NOT_OWNED, pos),
            )

    def move_plan(self, kind: str, name: str, delta: int):
        """스케줄 순서 변경: delta=-1 위로, +1 아래로."""
        order = [(p["kind"], p["name"]) for p in self.plans()]
        i = order.index((kind, name))
        j = i + delta
        if not 0 <= j < len(order):
            return
        order[i], order[j] = order[j], order[i]
        self.reorder_plans(order)

    def reorder_plans(self, order: list[tuple[str, str]]):
        """(kind, name) 순서대로 스케줄 위치를 다시 매긴다."""
        with self.conn:
            for pos, (k, n) in enumerate(order, start=1):
                self.conn.execute("UPDATE plans SET position = ? WHERE kind = ? AND name = ?", (pos, k, n))

    def remove_plan(self, kind: str, name: str):
        with self.conn:
            self.conn.execute("DELETE FROM plans WHERE kind = ? AND name = ?", (kind, name))

    def update_plan(self, kind: str, name: str, **fields):
        cols = {k: v for k, v in fields.items() if k in ("current", "target", "memo")}
        if not cols:
            return
        with self.conn:
            self.conn.execute(
                f"UPDATE plans SET {', '.join(f'{k} = ?' for k in cols)} WHERE kind = ? AND name = ?",
                (*cols.values(), kind, name),
            )

    def note(self) -> str:
        row = self.conn.execute("SELECT text FROM notes WHERE id = 1").fetchone()
        return row[0] if row else ""

    def save_note(self, text: str):
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO notes(id, text) VALUES (1, ?)", (text,))


def copies_needed(current: int, target: int) -> int:
    """미보유(-1)에서 0돌(명함)까지는 1장 필요."""
    return max(0, target - current)


def level_text(level: int) -> str:
    return "미보유" if level == NOT_OWNED else f"{level}돌"


def plans_to_text(plans: list[dict], note: str = "", row_info: dict | None = None) -> str:
    """메모장 형식 내보내기.

    row_info: (kind, name) → {"avg": 평균 뽑기 | None, "eta": 달성 예상 문구 | None}.
    주어지면 항목별 평균 뽑기·예상일과 합계도 적는다.
    """
    out = []
    total = 0.0
    for kind, label in KINDS.items():
        rows = [p for p in plans if p["kind"] == kind]
        if not rows:
            continue
        out.append(f"[{label}]")
        for p in rows:
            need = copies_needed(p["current"], p["target"])
            info = (row_info or {}).get((kind, p["name"]), {})
            line = f"- {p['name']}: {level_text(p['current'])} → {p['target']}돌"
            if need:
                extras = [f"필요 {need}장"]
                if info.get("avg") is not None:
                    total += info["avg"]
                    extras.append(f"평균 {info['avg']:,.0f}뽑")
                if info.get("eta"):
                    extras.append(info["eta"])
                line += f" ({', '.join(extras)})"
            if p["memo"]:
                line += f" / {p['memo']}"
            out.append(line)
        out.append("")
    if total:
        out += [f"평균 뽑기 합계: {total:,.0f}뽑", ""]
    if note.strip():
        out += ["[메모]", note.strip()]
    return "\n".join(out).strip()
