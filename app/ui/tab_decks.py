from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextBrowser, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app import config
from app.db import UNASSIGNED_REALM, Store
from app.deck_parser import Deck, DeckParseError, format_deck, format_decks, parse_deck
from app.reference import norm
from app.ui.tab_season import SeasonPage
from app.party_builder import Rules, conflicting_names, conflicts, find_combinations, internal_duplicates


def copy_to_clipboard(text: str):
    QGuiApplication.clipboard().setText(text)


def deck_html(deck: Deck, realms: dict[str, str | None], highlight: set[str] = frozenset()) -> str:
    def mark(text):
        return f"<span style='color:#e53935'><b>{text}</b></span>" if text in highlight else text

    rows = "".join(
        f"<tr><td><b>{mark(s.awaker)}</b><br><span style='color:gray'>{realms.get(s.awaker) or UNASSIGNED_REALM}</span></td>"
        f"<td>{'<br>'.join(mark(w) for w in s.wheels) or '-'}</td>"
        f"<td>{'<br>'.join(mark(c) for c in s.covenants) or '-'}</td></tr>"
        for s in deck.slots
    )
    return (
        f"<h3>{deck.name}</h3>"
        f"<table border='1' cellpadding='4' cellspacing='0' width='100%'>"
        f"<tr><th>각성체 (영역)</th><th>명륜</th><th>비밀계약</th></tr>{rows}</table>"
        f"<p>은열쇠: <b>{mark(deck.key) if deck.key else '-'}</b></p>"
        f"<p style='color:gray'>수호자: {deck.keeper or '-'} · 공유코드: {deck.share_code or '-'}</p>"
    )


class DeckListPage(QWidget):
    """덱 붙여넣기/저장/목록(계역별)/복사."""

    def __init__(self, store: Store, on_change):
        super().__init__()
        self.store = store
        self.on_change = on_change

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["덱 (대표 영역별)", "각성체"])
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.tree.currentItemChanged.connect(self._show_selected)

        self.paste = QPlainTextEdit()
        self.paste.setPlaceholderText("인게임 '편성 파티 공유' 텍스트를 여기에 붙여넣으세요.")
        btn_clip = QPushButton("클립보드에서 붙여넣기")
        btn_save = QPushButton("파싱 후 저장")
        btn_clip.clicked.connect(lambda: self.paste.setPlainText(QGuiApplication.clipboard().text()))
        btn_save.clicked.connect(self._save)

        self.preview = QTextBrowser()
        btn_copy = QPushButton("선택 덱 클립보드 복사")
        btn_rename = QPushButton("이름 변경")
        btn_delete = QPushButton("삭제")
        btn_copy.clicked.connect(self._copy)
        btn_rename.clicked.connect(self._rename)
        btn_delete.clicked.connect(self._delete)

        paste_box = QGroupBox("덱 등록")
        pl = QVBoxLayout(paste_box)
        pl.addWidget(self.paste)
        row = QHBoxLayout()
        row.addWidget(btn_clip)
        row.addWidget(btn_save)
        pl.addLayout(row)

        detail_box = QGroupBox("선택한 덱")
        dl = QVBoxLayout(detail_box)
        dl.addWidget(self.preview)
        row = QHBoxLayout()
        for b in (btn_copy, btn_rename, btn_delete):
            row.addWidget(b)
        dl.addLayout(row)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(paste_box, 1)
        rl.addWidget(detail_box, 2)

        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setSizes([400, 600])
        QVBoxLayout(self).addWidget(split)

        self.decks: dict[int, Deck] = {}
        self.refresh()

    def refresh(self):
        realms = self.store.awaker_realms()
        self.decks = {d.id: d for d in self.store.list_decks()}
        self.tree.clear()
        groups: dict[str, QTreeWidgetItem] = {}
        for d in self.decks.values():
            realm = self.store.deck_realm(d, realms)
            if realm not in groups:
                groups[realm] = QTreeWidgetItem(self.tree, [realm])
                groups[realm].setFlags(Qt.ItemIsEnabled)
            item = QTreeWidgetItem(groups[realm], [d.name, ", ".join(d.awakers)])
            item.setData(0, Qt.UserRole, d.id)
        for g in groups.values():
            g.setText(0, f"{g.text(0)} ({g.childCount()})")
        self.tree.expandAll()
        self.preview.clear()

    def _selected(self) -> Deck | None:
        item = self.tree.currentItem()
        did = item.data(0, Qt.UserRole) if item else None
        return self.decks.get(did)

    def _show_selected(self):
        d = self._selected()
        self.preview.setHtml(deck_html(d, self.store.awaker_realms()) if d else "")

    def _save(self):
        text = self.paste.toPlainText()
        try:
            deck = parse_deck(text, self.store.reference.covenants)
        except DeckParseError as e:
            QMessageBox.warning(self, "파싱 실패", str(e))
            return
        ref = self.store.reference
        warnings = internal_duplicates(deck, Rules(exclusive_groups=tuple(map(frozenset, ref.exclusive_groups))))
        warnings += [f"참조 데이터에 없음: {n}" for n in ref.unknown_names(deck)]
        if warnings and QMessageBox.question(
            self, "확인", "다음 항목을 확인해 주세요:\n- " + "\n- ".join(warnings) + "\n\n그래도 저장할까요?"
        ) != QMessageBox.Yes:
            return
        self.store.save_deck(deck, text)
        self.paste.clear()
        self.on_change()
        realms = self.store.awaker_realms()
        missing = [a for a in deck.awakers if not realms.get(a)]
        if missing:
            QMessageBox.information(
                self, "영역 미지정",
                "영역을 모르는 각성체: " + ", ".join(missing) + "\n'각성체 영역' 탭에서 지정해 주세요.",
            )

    def _copy(self):
        if d := self._selected():
            copy_to_clipboard(format_deck(d))

    def _rename(self):
        d = self._selected()
        if not d:
            return
        name, ok = QInputDialog.getText(self, "이름 변경", "새 덱 이름:", text=d.name)
        if ok and name.strip():
            self.store.rename_deck(d.id, name.strip())
            self.on_change()

    def _delete(self):
        d = self._selected()
        if d and QMessageBox.question(self, "삭제", f"'{d.name}' 덱을 삭제할까요?") == QMessageBox.Yes:
            self.store.delete_deck(d.id)
            self.on_change()


class RealmPage(QWidget):
    """각성체별 영역 확인/직접 지정."""

    def __init__(self, store: Store, on_change):
        super().__init__()
        self.store = store
        self.on_change = on_change
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["각성체", "참조 데이터 영역", "직접 지정 (우선)"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("덱에 등장한 각성체 목록입니다. 영역은 참조 데이터(Morimens.Info.kr)에서 자동으로 채워지며,"
                                " 신규 캐릭터 등 빈 칸만 직접 지정하면 됩니다."))
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self):
        overrides = self.store.awaker_overrides()
        options = config.REALMS + sorted({r for r in overrides.values() if r} - set(config.REALMS))
        self.table.setRowCount(0)
        self.table.setRowCount(len(overrides))
        for row, (name, realm) in enumerate(overrides.items()):
            for col, text in enumerate((name, self.store.reference.realm_of(name) or "(없음)")):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemIsEnabled)
                self.table.setItem(row, col, item)
            box = QComboBox()
            box.setEditable(True)
            box.addItem("")
            box.addItems(options)
            box.setCurrentText(realm or "")
            box.currentTextChanged.connect(lambda text, n=name: self._set(n, text))
            self.table.setCellWidget(row, 2, box)

    def _set(self, name: str, realm: str):
        self.store.set_realm(name, realm.strip() or None)
        self.on_change(skip=self)


class PartyBuilderPage(QWidget):
    """융재: 여러 파티를 겹치지 않게 편성."""

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.decks: list[Deck] = []

        self.count = QSpinBox()
        self.count.setRange(1, 8)
        self.count.setValue(3)
        self.count.valueChanged.connect(self._rebuild_slots)
        self.chk_awaker = QCheckBox("각성체")
        self.chk_wheel = QCheckBox("명륜")
        self.chk_key = QCheckBox("은열쇠")
        self.chk_cov = QCheckBox("비밀계약")
        for c in (self.chk_awaker, self.chk_wheel, self.chk_key, self.chk_cov):
            c.setChecked(c is not self.chk_cov)
            c.toggled.connect(self._validate)
        self.realm_filter = QComboBox()
        self.realm_filter.currentIndexChanged.connect(self._validate)

        top = QHBoxLayout()
        top.addWidget(QLabel("파티 수"))
        top.addWidget(self.count)
        top.addSpacing(20)
        top.addWidget(QLabel("중복 금지:"))
        for c in (self.chk_awaker, self.chk_wheel, self.chk_key, self.chk_cov):
            top.addWidget(c)
        top.addSpacing(20)
        top.addWidget(QLabel("자동 조합 영역 필터"))
        top.addWidget(self.realm_filter)
        top.addStretch()

        self.slot_box = QGroupBox("수동 편성")
        self.slot_layout = QVBoxLayout(self.slot_box)
        self.slot_combos: list[QComboBox] = []

        btn_auto = QPushButton("자동 조합 찾기")
        btn_auto.clicked.connect(self._auto)
        self.combo_list = QListWidget()
        self.combo_list.currentItemChanged.connect(self._apply_combo)
        auto_box = QGroupBox("자동 조합 후보 (서로 겹치지 않는 조합)")
        al = QVBoxLayout(auto_box)
        al.addWidget(btn_auto)
        al.addWidget(self.combo_list)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(self.slot_box)
        ll.addWidget(auto_box, 1)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.preview = QTextBrowser()
        btn_copy = QPushButton("편성 전체 클립보드 복사")
        btn_copy.clicked.connect(self._copy_all)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.status)
        rl.addWidget(self.preview, 1)
        rl.addWidget(btn_copy)

        split = QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([450, 550])

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(split, 1)
        self.refresh()

    def _rules(self) -> Rules:
        return Rules(
            awakers=self.chk_awaker.isChecked(),
            wheels=self.chk_wheel.isChecked(),
            keys=self.chk_key.isChecked(),
            covenants=self.chk_cov.isChecked(),
            exclusive_groups=tuple(map(frozenset, self.store.reference.exclusive_groups)),
        )

    def refresh(self):
        self.decks = self.store.list_decks()
        realms = self.store.awaker_realms()
        self.deck_realms = [self.store.deck_realm(d, realms) for d in self.decks]
        current = self.realm_filter.currentText()
        self.realm_filter.blockSignals(True)
        self.realm_filter.clear()
        self.realm_filter.addItem("전체")
        self.realm_filter.addItems(sorted(set(self.deck_realms)))
        self.realm_filter.setCurrentText(current or "전체")
        self.realm_filter.blockSignals(False)
        self.combo_list.clear()
        self._rebuild_slots()

    def _rebuild_slots(self):
        prev = [c.currentData() for c in self.slot_combos]
        for c in self.slot_combos:
            self.slot_layout.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self.slot_combos = []
        for i in range(self.count.value()):
            box = QComboBox()
            box.addItem(f"파티 {i + 1}: (선택 안 함)", None)
            for idx, d in enumerate(self.decks):
                box.addItem(f"파티 {i + 1}: [{self.deck_realms[idx]}] {d.name} — {', '.join(d.awakers)}", idx)
            if i < len(prev) and prev[i] is not None and prev[i] < len(self.decks):
                box.setCurrentIndex(prev[i] + 1)
            box.currentIndexChanged.connect(self._validate)
            self.slot_layout.addWidget(box)
            self.slot_combos.append(box)
        self._validate()

    def _chosen(self) -> list[Deck]:
        return [self.decks[c.currentData()] for c in self.slot_combos if c.currentData() is not None]

    def _validate(self):
        chosen = self._chosen()
        realms = self.store.awaker_realms()
        rules = self._rules()
        found = conflicts(chosen, rules)
        bad_names = conflicting_names(chosen, rules)
        same_deck = len({d.id for d in chosen}) < len(chosen)
        if not chosen:
            self.status.setText("파티를 선택하거나 자동 조합을 찾아보세요.")
        elif found or same_deck:
            display = {norm(x): x for d in chosen for x in [*d.awakers, *d.wheels, *d.covenants, d.key or ""]}
            display.update({norm(x): x for g in self.store.reference.exclusive_groups for x in g})
            lines = [f"{kind} <b>{' / '.join(display.get(n, n) for n in name.split('/'))}</b> → " + ", ".join(chosen[i].name for i in idxs)
                     for (kind, name), idxs in sorted(found.items())]
            if same_deck:
                lines.insert(0, "같은 덱이 여러 번 선택되었습니다.")
            self.status.setText("<span style='color:#e53935'><b>중복 있음</b></span><br>" + "<br>".join(lines))
        else:
            self.status.setText(f"<span style='color:#43a047'><b>중복 없음</b></span> — {len(chosen)}개 파티")
        self.preview.setHtml("<hr>".join(deck_html(d, realms, bad_names) for d in chosen))

    def _auto(self):
        realm = self.realm_filter.currentText()
        pool = [i for i, r in enumerate(self.deck_realms) if realm in ("", "전체") or r == realm]
        combos = find_combinations([self.decks[i] for i in pool], self.count.value(), self._rules())
        self.combo_list.clear()
        if not combos:
            self.combo_list.addItem("조건을 만족하는 조합이 없습니다.")
            return
        for combo in combos:
            idxs = [pool[i] for i in combo]
            item = QListWidgetItem(" / ".join(self.decks[i].name for i in idxs))
            item.setData(Qt.UserRole, idxs)
            self.combo_list.addItem(item)
        if len(combos) >= 200:
            self.combo_list.addItem("(후보가 많아 200개까지만 표시)")

    def _apply_combo(self, item):
        idxs = item.data(Qt.UserRole) if item else None
        if not idxs:
            return
        for box, idx in zip(self.slot_combos, idxs):
            box.setCurrentIndex(idx + 1)

    def _copy_all(self):
        chosen = self._chosen()
        if chosen:
            copy_to_clipboard(format_decks(chosen))


class DecksTab(QTabWidget):
    def __init__(self, store: Store, season: dict):
        super().__init__()
        self.pages = [
            DeckListPage(store, self.refresh_all),
            RealmPage(store, self.refresh_all),
            PartyBuilderPage(store),
            SeasonPage(store, season),
        ]
        for page, title in zip(self.pages, ["덱 등록/목록", "각성체 영역", "융재 편성", "이번 융재"]):
            self.addTab(page, title)

    def refresh_all(self, skip=None):
        for page in self.pages:
            if page is not skip:
                page.refresh()
