import sqlite3

import pytest

from app.db import Store
from app.deck_parser import Deck, Slot


def test_backup_restore_roundtrip(tmp_path):
    s = Store(tmp_path / "a.db")
    s.save_deck(Deck(name="덱1", slots=[Slot("툴루", ["거인의 검"])], key="쥐의 지혜"))
    s.add_plan("awaker", "툴루")
    s.set_setting("gacha.stones", 12345)
    backup = tmp_path / "backup.db"
    s.backup_to(backup)
    assert Store.is_toolkit_db(backup)

    # 백업 이후 변경 → 복원하면 백업 시점으로 돌아간다
    s.delete_deck(s.list_decks()[0].id)
    s.remove_plan("awaker", "툴루")
    s.set_setting("gacha.stones", 0)
    s.restore_from(backup)
    assert [d.name for d in s.list_decks()] == ["덱1"]
    assert [p["name"] for p in s.plans()] == ["툴루"]
    assert s.get_int("gacha.stones") == 12345


def test_restore_rejects_foreign_file(tmp_path):
    other = tmp_path / "other.db"
    sqlite3.connect(other).execute("CREATE TABLE x (a)").connection.close()
    (tmp_path / "text.db").write_text("not sqlite")
    s = Store(tmp_path / "a.db")
    assert not Store.is_toolkit_db(other)
    assert not Store.is_toolkit_db(tmp_path / "text.db")
    with pytest.raises(ValueError):
        s.restore_from(other)


def test_migration_adds_pool_column(tmp_path):
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE custom_items (kind TEXT, name TEXT, realm TEXT, grade TEXT, PRIMARY KEY (kind, name))")
    con.execute("INSERT INTO custom_items VALUES ('awaker', '옛캐릭', '혼돈', NULL)")
    con.commit()
    con.close()
    s = Store(path)
    assert [x for x in s.catalog("awaker") if x["custom"]][0]["pool"] == "한정"


def test_pull_log_and_settings(tmp_path):
    s = Store(tmp_path / "a.db")
    s.log_pull("limited_char", "miss", 10, 3, 0, spent_stones=2000)
    s.log_pull("limited_char", "lose", 1, 13, 0, spent_tickets=1)
    assert s.pull_stats("limited_char") == {"total": 11, "pickups": 0, "losses": 1}
    last = s.pop_pull("limited_char")
    assert last["result"] == "lose" and last["prev_pity"] == 13 and last["spent_tickets"] == 1
    assert s.pull_stats("limited_char")["total"] == 10
    assert s.pop_pull("limited_wheel") is None
    assert s.get_int("missing", 7) == 7


def test_clear_pulls_only_that_banner(tmp_path):
    s = Store(tmp_path / "a.db")
    s.log_pull("limited_char", "miss", 5, 0, 0)
    s.log_pull("limited_char", "lose", 1, 5, 0)
    s.log_pull("limited_wheel", "miss", 5, 0, 0)
    assert s.clear_pulls("limited_char") == 2
    assert s.pull_stats("limited_char")["total"] == 0
    assert s.pull_stats("limited_wheel")["total"] == 5
