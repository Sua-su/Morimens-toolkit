"""이번 융재금구 기수 정보: 웨이브별 맵·보스·시작 유물·인기 각성체·인기 파티."""
import re
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QSplitter, QTextBrowser, QVBoxLayout, QWidget

from app.db import Store
from app.reference import norm
from app.ui.season_map import SeasonMap

_PLACEHOLDER_RE = re.compile(r"\[[^\]]*\]")


def _clean(desc: str) -> str:
    """게임 수식 자리표시자([Heal:Arg1] 등)는 'N'으로 줄인다."""
    return _PLACEHOLDER_RE.sub("N", desc)


class SeasonPage(QWidget):
    def __init__(self, store: Store, season: dict):
        super().__init__()
        self.store = store
        self.season = season

        period = season.get("period")
        records = season.get("records", 0)
        header = QLabel(
            f"<b>융재금구 {period}기</b> · 클리어 기록 {records:,}건 집계 (Morimens.Info.kr)"
            if period else "융재 정보가 없습니다. 메뉴의 '데이터 → 참조 데이터 갱신'으로 받아오세요."
        )
        self.waves = QListWidget()
        for w in season.get("waves", []):
            boss = ", ".join(w.get("bosses", [])) or "-"
            self.waves.addItem(f"{w['wave']}웨이브 — {boss}")
        self.waves.currentRowChanged.connect(self._show)
        self.map = SeasonMap()
        self.view = QTextBrowser()

        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self.map)
        right.addWidget(self.view)
        right.setSizes([380, 420])
        split = QSplitter()
        split.addWidget(self.waves)
        split.addWidget(right)
        split.setSizes([300, 800])
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(header)
        top.addStretch()
        layout.addLayout(top)
        layout.addWidget(split, 1)
        if self.waves.count():
            self.waves.setCurrentRow(0)

    def refresh(self):
        self._show(self.waves.currentRow())

    def _my_awakers(self) -> set[str]:
        return {norm(a) for d in self.store.list_decks() for a in d.awakers}

    def _show(self, row: int):
        waves = self.season.get("waves", [])
        if not 0 <= row < len(waves):
            self.map.set_nodes([])
            self.view.clear()
            return
        w = waves[row]
        self.map.set_nodes(w.get("map", []))
        mine = self._my_awakers()

        def name(n: str) -> str:
            text = escape(n)
            return f"<b style='color:#43a047'>{text} ✓</b>" if norm(n) in mine else text

        relics = "".join(f"<li><b>{escape(r['name'])}</b> — {escape(_clean(r['desc']))}</li>" for r in w.get("relics", []))
        awakers = "".join(
            f"<tr><td>{i}</td><td>{name(a['name'])}</td><td align='right'>{a['rate'] * 100:.1f}%</td></tr>"
            for i, a in enumerate(w.get("awakers", []), start=1)
        )
        parties = "".join(
            f"<li>{' / '.join(name(a) for a in p['awakers'])}"
            + (f" <span style='color:gray'>({p['rate'] * 100:.1f}%)</span>" if p.get("rate") else "")
            + "</li>"
            for p in w.get("parties", [])
        )
        elites = ", ".join(map(escape, w.get("elites", []))) or "-"
        self.view.setHtml(
            f"<h3>{w['wave']}웨이브</h3>"
            f"<p>보스: <b>{', '.join(map(escape, w.get('bosses', []))) or '-'}</b> · 엘리트: {elites}</p>"
            f"<h4>시작 유물</h4><ul>{relics or '<li>-</li>'}</ul>"
            f"<h4>인기 각성체 (난이도 {w.get('difficulty') or '-'} · 기록 {w.get('records', 0):,}건)</h4>"
            f"<table cellpadding='3'><tr><th>#</th><th align='left'>각성체</th><th>사용률</th></tr>{awakers}</table>"
            f"<h4>인기 파티</h4><ol>{parties or '<li>-</li>'}</ol>"
            "<p style='color:gray'>✓ = 내 저장 덱에 있는 각성체</p>"
        )
