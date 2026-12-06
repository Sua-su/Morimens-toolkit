from app.config import LINKS_PATH
from app.ui.links_dialog import load_links


def test_links_file_is_valid():
    groups = load_links(LINKS_PATH)
    assert [g["title"] for g in groups] == ["한국", "일본", "중국", "글로벌 / 공식"]
    urls = [link["url"] for g in groups for link in g["links"]]
    assert all(u.startswith("https://") for u in urls)
    assert len(urls) == len(set(urls))
    assert all(link["title"] for g in groups for link in g["links"])


def test_missing_links_file_is_empty(tmp_path):
    assert load_links(tmp_path / "none.json") == []
