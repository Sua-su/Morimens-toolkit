"""외부 위키·커뮤니티 링크 (data/links.json)."""
import json
from html import escape
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMenu, QTextBrowser, QVBoxLayout


def load_links(path: Path) -> list[dict]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("groups", [])
    except (OSError, ValueError):
        return []


def open_url(url: str):
    QDesktopServices.openUrl(QUrl(url))


def fill_menu(menu: QMenu, groups: list[dict]):
    """그룹별 하위 메뉴로 링크를 넣는다."""
    for group in groups:
        sub = menu.addMenu(group["title"])
        for link in group["links"]:
            action = sub.addAction(link["title"], lambda u=link["url"]: open_url(u))
            action.setToolTip(link.get("desc", ""))
        sub.setToolTipsVisible(True)


class LinksDialog(QDialog):
    def __init__(self, groups: list[dict], parent=None):
        super().__init__(parent)
        self.setWindowTitle("링크 모음")
        self.resize(640, 620)
        view = QTextBrowser()
        view.setOpenLinks(False)
        view.document().setDefaultStyleSheet("a { color: #4fa3ff; }")
        view.anchorClicked.connect(lambda url: open_url(url.toString()))
        html = []
        for group in groups:
            html.append(f"<h3>{escape(group['title'])}</h3><ul>")
            for link in group["links"]:
                desc = f"<br><span style='color:gray'>{escape(link['desc'])}</span>" if link.get("desc") else ""
                html.append(f"<li><a href='{escape(link['url'])}'>{escape(link['title'])}</a>{desc}</li>")
            html.append("</ul>")
        html.append("<p style='color:gray'>각 사이트의 내용은 해당 사이트에 있으며, 이 앱에는 복사하지 않습니다.</p>")
        view.setHtml("".join(html))
        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.button(QDialogButtonBox.Close).setText("닫기")
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(view)
        layout.addWidget(buttons)
