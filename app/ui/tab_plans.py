"""육성 메모 / 스케줄: 전체 캐릭터·명륜에서 고르고(직접 추가 가능), 몇 돌까지 할지와 평균 뽑기·달성 예상일."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from app import config
from app.db import KINDS, Store, copies_needed, plans_to_text

ALL = "전체"
BANNER_LABEL = {"limited_char": "한정", "standard_specific": "상시", "limited_wheel": "명륜", None: "SR"}
POOL_ORDER = {"한정": 0, "상시": 1, "명륜": 2}
(COL_NAME, COL_BANNER, COL_CUR, COL_TARGET, COL_NEED, COL_AVG, COL_CUM, COL_ETA, COL_MEMO) = range(9)
HEADERS = ["이름", "배너", "현재 돌", "목표 돌", "필요", "평균 뽑기", "누적 (순서대로)", "달성 예상일", "메모"]
OK_COLOR, SHORT_COLOR = QColor("#43a047"), QColor("#e53935")
SORTS = {"awaker": ["이름순", "영역순", "한정·상시순"], "wheel": ["이름순", "등급순", "전용 먼저"]}
GRADE_ORDER = {"UR": 0, "SSR": 1, "SR": 2, "R": 3, "N": 4}


def realm_key(realm: str) -> int:
    return config.REALMS.index(realm) if realm in config.REALMS else len(config.REALMS)


class PlansTab(QWidget):
    """gacha_tab: 1장당 평균 뽑기, 현재 가능한 뽑기 수, 수입 기반 달성 예상일을 가져오는 가챠 탭."""

    def __init__(self, store: Store, gacha_tab, send_to_gacha):
        super().__init__()
        self.store = store
        self.gacha_tab = gacha_tab
        self.send_to_gacha = send_to_gacha
        self._loading = False
        self._avg_cache: dict[str, float] = {}
        gacha_tab.resources_changed.connect(lambda _: self._update_needs())

        # ---- 왼쪽: 전체 목록 ----
        self.kind_box = QComboBox()
        for key, label in KINDS.items():
            self.kind_box.addItem(label, key)
        self.filter_box = QComboBox()
        self.pool_box = QComboBox()
        self.sort_box = QComboBox()
        self.search = QLineEdit()
        self.search.setPlaceholderText("이름 검색")
        self.search.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.itemChanged.connect(self._toggled)

        self.kind_box.currentIndexChanged.connect(self._kind_changed)
        for box in (self.filter_box, self.pool_box, self.sort_box):
            box.currentIndexChanged.connect(self._fill_list)
        self.search.textChanged.connect(self._fill_list)

        filters = QHBoxLayout()
        filters.addWidget(self.kind_box)
        filters.addWidget(self.filter_box)
        filters.addWidget(self.pool_box)
        filters2 = QHBoxLayout()
        filters2.addWidget(self.search, 1)
        filters2.addWidget(self.sort_box)

        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("목록에 없는 캐릭터/명륜 이름")
        self.new_attr = QComboBox()
        self.new_attr.setEditable(True)
        self.new_pool = QComboBox()
        self.new_pool.addItems(["한정", "상시"])
        btn_add = QPushButton("추가")
        btn_add.clicked.connect(self._add_custom)
        self.new_name.returnPressed.connect(self._add_custom)
        btn_del_custom = QPushButton("선택한 직접 추가 항목 삭제")
        btn_del_custom.clicked.connect(self._delete_custom)
        add_box = QGroupBox("직접 추가")
        af = QFormLayout(add_box)
        af.addRow(self.new_name)
        row = QHBoxLayout()
        row.addWidget(self.new_attr, 1)
        row.addWidget(self.new_pool)
        row.addWidget(btn_add)
        af.addRow(row)
        af.addRow(btn_del_custom)

        left_box = QGroupBox("전체 목록 (체크하면 스케줄에 추가)")
        ll = QVBoxLayout(left_box)
        ll.addLayout(filters)
        ll.addLayout(filters2)
        ll.addWidget(self.list, 1)
        ll.addWidget(add_box)

        # ---- 오른쪽: 돌파 스케줄 + 메모장 ----
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        header = self.table.horizontalHeader()
        for col in range(len(HEADERS)):
            header.setSectionResizeMode(col, QHeaderView.Interactive)  # 숫자 열 너비는 _update_needs에서 맞춤
        header.setSectionResizeMode(COL_MEMO, QHeaderView.Stretch)
        self.table.setColumnWidth(COL_NAME, 120)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.itemChanged.connect(self._memo_edited)

        self.total = QLabel()
        self.total.setWordWrap(True)
        self.total.setTextFormat(Qt.RichText)
        btn_up = QPushButton("▲ 위로")
        btn_down = QPushButton("▼ 아래로")
        btn_sort = QPushButton("정렬 ▾")
        sort_menu = QMenu(btn_sort)
        sort_menu.addAction("필요 장수 많은 순", lambda: self._sort_schedule("need"))
        sort_menu.addAction("영역별", lambda: self._sort_schedule("realm"))
        sort_menu.addAction("한정 → 상시 → 명륜", lambda: self._sort_schedule("pool"))
        btn_sort.setMenu(sort_menu)
        btn_gacha = QPushButton("선택 행 → 가챠 계산기")
        btn_remove = QPushButton("선택 행 삭제")
        btn_copy = QPushButton("메모장 형식으로 복사")
        btn_up.clicked.connect(lambda: self._move(-1))
        btn_down.clicked.connect(lambda: self._move(1))
        btn_gacha.clicked.connect(self._to_gacha)
        btn_remove.clicked.connect(self._remove_selected)
        btn_copy.clicked.connect(self._copy_text)
        buttons = QHBoxLayout()
        for b in (btn_up, btn_down, btn_sort, btn_gacha, btn_remove, btn_copy):
            buttons.addWidget(b)

        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("자유 메모 (자동 저장)\n예) 다음 픽업 툴루 3돌까지, 명륜은 1돌만")
        self._note_timer = QTimer(self, singleShot=True, interval=500)
        self._note_timer.timeout.connect(lambda: self.store.save_note(self.note.toPlainText()))
        self.note.textChanged.connect(self._note_timer.start)

        plan_box = QGroupBox("돌파 스케줄 (위에서부터 순서대로 뽑는다고 보고 누적 계산)")
        pl = QVBoxLayout(plan_box)
        pl.addWidget(self.table, 1)
        pl.addWidget(self.total)
        pl.addLayout(buttons)
        note_box = QGroupBox("메모장")
        QVBoxLayout(note_box).addWidget(self.note)

        right = QSplitter(Qt.Vertical)
        right.addWidget(plan_box)
        right.addWidget(note_box)
        right.setSizes([500, 200])

        split = QSplitter()
        split.addWidget(left_box)
        split.addWidget(right)
        split.setSizes([330, 900])
        QVBoxLayout(self).addWidget(split)

        self.refresh()

    def refresh(self):
        """처음 표시·백업 불러오기 후 전체 다시 그리기."""
        self.note.blockSignals(True)
        self.note.setPlainText(self.store.note())
        self.note.blockSignals(False)
        self._kind_changed()
        self._fill_table()

    def _avg(self, banner_key: str | None) -> float | None:
        if banner_key is None:
            return None
        if banner_key not in self._avg_cache:
            self._avg_cache[banner_key] = self.gacha_tab.avg_pulls_per_copy(banner_key)
        return self._avg_cache[banner_key]

    # ---- 목록 ----
    def _kind(self) -> str:
        return self.kind_box.currentData()

    def _kind_changed(self):
        kind = self._kind()
        attr = "realm" if kind == "awaker" else "grade"
        values = sorted({x[attr] for x in self.store.catalog(kind) if x[attr]},
                        key=lambda v: (realm_key(v), GRADE_ORDER.get(v, 9), v))
        for box in (self.filter_box, self.pool_box, self.sort_box):
            box.blockSignals(True)
            box.clear()
        self.filter_box.addItem(f"{'영역' if kind == 'awaker' else '등급'}: {ALL}", None)
        for v in values:
            self.filter_box.addItem(v, v)
        if kind == "awaker":
            for label, value in ((f"한정/상시: {ALL}", None), ("한정만", "한정"), ("상시만", "상시")):
                self.pool_box.addItem(label, value)
        else:
            for label, value in ((f"전용: {ALL}", None), ("전용만", True), ("일반만", False)):
                self.pool_box.addItem(label, value)
        self.sort_box.addItems(SORTS[kind])
        for box in (self.filter_box, self.pool_box, self.sort_box):
            box.blockSignals(False)
        self.new_attr.clear()
        self.new_attr.addItems([""] + (config.REALMS if kind == "awaker" else ["SSR", "SR", "R"]))
        self.new_attr.setToolTip("영역" if kind == "awaker" else "등급")
        self.new_pool.setVisible(kind == "awaker")
        self._fill_list()

    def _sorted_catalog(self, kind: str) -> list[dict]:
        items = self.store.catalog(kind)
        sort = self.sort_box.currentText()
        if sort == "영역순":
            items.sort(key=lambda x: (realm_key(x["realm"]), x["name"]))
        elif sort == "한정·상시순":
            items.sort(key=lambda x: (POOL_ORDER.get(x["pool"], 9), realm_key(x["realm"]), x["name"]))
        elif sort == "등급순":
            items.sort(key=lambda x: (GRADE_ORDER.get(x["grade"], 9), x["name"]))
        elif sort == "전용 먼저":
            items.sort(key=lambda x: (not x["exclusive"], GRADE_ORDER.get(x["grade"], 9), x["name"]))
        else:
            items.sort(key=lambda x: x["name"])
        return items

    def _fill_list(self):
        kind = self._kind()
        attr = "realm" if kind == "awaker" else "grade"
        wanted = self.filter_box.currentData()
        pool = self.pool_box.currentData()
        query = self.search.text().strip().replace(" ", "")
        planned = {p["name"] for p in self.store.plans() if p["kind"] == kind}
        self._loading = True
        self.list.clear()
        for x in self._sorted_catalog(kind):
            if wanted and x[attr] != wanted:
                continue
            if pool is not None and (x["pool"] if kind == "awaker" else x["exclusive"]) != pool:
                continue
            if query and query not in x["name"].replace(" ", ""):
                continue
            tags = []
            if kind == "awaker" and x["pool"]:
                tags.append(f"[{x['pool']}]" + (" SR" if x["grade"] == "SR" else ""))
            if kind == "wheel" and x["exclusive"]:
                tags.append("[전용]")
            if x["custom"]:
                tags.append("★직접 추가")
            label = x["name"] + (f"  ({x[attr]})" if x[attr] else "") + ("  " + " ".join(tags) if tags else "")
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, x["name"])
            item.setData(Qt.UserRole + 1, x["custom"])
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if x["name"] in planned else Qt.Unchecked)
            self.list.addItem(item)
        self._loading = False

    def _toggled(self, item: QListWidgetItem):
        if self._loading:
            return
        name = item.data(Qt.UserRole)
        if item.checkState() == Qt.Checked:
            self.store.add_plan(self._kind(), name)
        else:
            self.store.remove_plan(self._kind(), name)
        self._fill_table()

    def _add_custom(self):
        name = self.new_name.text().strip()
        if not name:
            return
        kind = self._kind()
        attr = self.new_attr.currentText().strip()
        if kind == "awaker":
            self.store.add_custom_item(kind, name, realm=attr, pool=self.new_pool.currentText())
        else:
            self.store.add_custom_item(kind, name, grade=attr)
        self.store.add_plan(kind, name)
        self.new_name.clear()
        self._kind_changed()
        self._fill_table()

    def _delete_custom(self):
        item = self.list.currentItem()
        if not item or not item.data(Qt.UserRole + 1):
            QMessageBox.information(self, "삭제", "목록에서 '★직접 추가' 항목을 선택하세요.")
            return
        name = item.data(Qt.UserRole)
        if QMessageBox.question(self, "삭제", f"'{name}'을(를) 목록에서 삭제할까요?") == QMessageBox.Yes:
            self.store.delete_custom_item(self._kind(), name)
            self._kind_changed()
            self._fill_table()

    # ---- 돌파 스케줄 표 ----
    def _fill_table(self):
        plans = self.store.plans()
        self._loading = True
        self.table.setRowCount(0)
        self.table.setRowCount(len(plans))
        for row, p in enumerate(plans):
            banner = self.store.plan_banner(p["kind"], p["name"])
            name_item = QTableWidgetItem(p["name"])
            name_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            name_item.setData(Qt.UserRole, (p["kind"], p["name"]))
            name_item.setData(Qt.UserRole + 1, banner)
            self.table.setItem(row, COL_NAME, name_item)
            banner_item = QTableWidgetItem(BANNER_LABEL[banner])
            banner_item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            banner_item.setTextAlignment(Qt.AlignCenter)
            if banner is None:
                banner_item.setToolTip("SR 캐릭터는 특정 SR 확률 정보가 없어 평균 뽑기 계산에서 제외합니다.")
            elif banner == "standard_specific":
                banner_item.setToolTip("상시 배너에서 이 캐릭터가 나올 확률로 계산 (픽업 보장 없음)")
            self.table.setItem(row, COL_BANNER, banner_item)
            for col, field in ((COL_CUR, "current"), (COL_TARGET, "target")):
                spin = QSpinBox()
                spin.setRange(config.NOT_OWNED if field == "current" else 0, config.MAX_BREAKTHROUGH)
                if field == "current":
                    spin.setSpecialValueText("미보유")
                spin.setSuffix(" 돌")
                spin.setMinimumWidth(100)
                spin.setValue(p[field])
                spin.valueChanged.connect(
                    lambda v, k=p["kind"], n=p["name"], f=field: self._spin_changed(k, n, f, v))
                self.table.setCellWidget(row, col, spin)
            for col in (COL_NEED, COL_AVG, COL_CUM, COL_ETA):
                item = QTableWidgetItem()
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, item)
            self.table.setItem(row, COL_MEMO, QTableWidgetItem(p["memo"]))
        self._loading = False
        self._update_needs()

    def _row_key(self, row: int) -> tuple[str, str]:
        return self.table.item(row, COL_NAME).data(Qt.UserRole)

    def _row_banner(self, row: int) -> str | None:
        return self.table.item(row, COL_NAME).data(Qt.UserRole + 1)

    def _spin_changed(self, kind, name, field, value):
        self.store.update_plan(kind, name, **{field: value})
        self._update_needs()

    def _memo_edited(self, item: QTableWidgetItem):
        if self._loading or item.column() != COL_MEMO:
            return
        kind, name = self._row_key(item.row())
        self.store.update_plan(kind, name, memo=item.text())

    def _row_need(self, row: int) -> int:
        return copies_needed(self.table.cellWidget(row, COL_CUR).value(),
                             self.table.cellWidget(row, COL_TARGET).value())

    def _schedule(self) -> list[dict]:
        """행별 필요 장수·평균 뽑기·누적·예상일."""
        out, cum = [], 0.0
        for row in range(self.table.rowCount()):
            need = self._row_need(row)
            per = self._avg(self._row_banner(row))
            avg = need * per if per is not None and need else None
            if avg:
                cum += avg
            out.append({"row": row, "key": self._row_key(row), "need": need, "avg": avg,
                        "cum": cum if avg else None,
                        "eta": self.gacha_tab.eta_for(cum) if avg else None})
        return out

    def _update_needs(self):
        if self._loading:
            return
        have = self.gacha_tab.available_pulls()
        cost = self.gacha_tab.cost
        copies = {k: 0 for k in KINDS}
        cum = 0.0
        for r in self._schedule():
            row = r["row"]
            copies[r["key"][0]] += r["need"]
            target = self.table.cellWidget(row, COL_TARGET).value()
            self.table.item(row, COL_NEED).setText(f"{r['need']}장" if r["need"] else "완료" if target else "-")
            self.table.item(row, COL_AVG).setText(f"{r['avg']:,.0f}뽑" if r["avg"] else "-")
            cum_item = self.table.item(row, COL_CUM)
            eta_item = self.table.item(row, COL_ETA)
            if r["cum"] is None:
                cum_item.setText("-")
                eta_item.setText("-")
                continue
            cum = r["cum"]
            ok = cum <= have
            cum_item.setText(f"{cum:,.0f}뽑")
            cum_item.setForeground(OK_COLOR if ok else SHORT_COLOR)
            cum_item.setToolTip(f"{cum * cost:,.0f}돌 · 현재 {have:,}뽑으로 " + ("가능" if ok else "부족"))
            eta_item.setText(r["eta"])
            eta_item.setForeground(OK_COLOR if ok else self.palette().text().color())
        for col, min_width in ((COL_BANNER, 50), (COL_CUR, 105), (COL_TARGET, 105), (COL_NEED, 60),
                               (COL_AVG, 80), (COL_CUM, 105), (COL_ETA, 150)):
            self.table.resizeColumnToContents(col)
            self.table.setColumnWidth(col, max(self.table.columnWidth(col), min_width))
        short = max(0, round(cum) - have)
        if short:
            status = f"<span style='color:{SHORT_COLOR.name()}'><b>부족 {short:,}뽑 ({short * cost:,}돌)</b></span>"
            if not self.gacha_tab.income().empty:
                status += f" · 수입 기준 전부 달성: <b>{self.gacha_tab.eta_for(cum)}</b>"
        else:
            status = f"<span style='color:{OK_COLOR.name()}'><b>평균적으로 충분</b></span>"
        per = {label: self._avg(key) for key, label in BANNER_LABEL.items() if key}
        self.total.setText(
            "필요 합계 — " + " / ".join(f"{KINDS[k]} {v}장" for k, v in copies.items())
            + f" · 평균 <b>{cum:,.0f}뽑</b> ({cum * cost:,.0f}돌)<br>"
            f"현재 보유 {have:,}뽑 (가챠 탭의 돌·가챠권 기준) → {status}<br>"
            "<span style='color:gray'>1장당 평균: " + " · ".join(f"{k} {v:.1f}뽑" for k, v in per.items())
            + " (천장 0부터) · 달성 예상일은 가챠 탭의 '재화 수입 예측' 기준</span>"
        )

    def _sort_schedule(self, how: str):
        plans = self.store.plans()
        info = {(p["kind"], p["name"]): self.store.plan_info(p["kind"], p["name"]) for p in plans}

        def key(p):
            i = info[(p["kind"], p["name"])]
            if how == "need":
                return -copies_needed(p["current"], p["target"])
            if how == "realm":
                return (p["kind"] != "awaker", realm_key(i["realm"]))
            return POOL_ORDER.get(i["pool"], 9)

        self.store.reorder_plans([(p["kind"], p["name"]) for p in sorted(plans, key=key)])  # 안정 정렬
        self._fill_table()

    def _move(self, delta: int):
        rows = self._selected_rows()
        if len(rows) != 1:
            return
        kind, name = self._row_key(rows[0])
        self.store.move_plan(kind, name, delta)
        self._fill_table()
        self.table.selectRow(max(0, min(rows[0] + delta, self.table.rowCount() - 1)))

    def _selected_rows(self) -> list[int]:
        return sorted({i.row() for i in self.table.selectedIndexes()})

    def _to_gacha(self):
        rows = self._selected_rows()
        if not rows:
            QMessageBox.information(self, "가챠 계산기", "돌파 스케줄 표에서 행을 선택하세요.")
            return
        banners = {self._row_banner(r) for r in rows}
        if None in banners:
            QMessageBox.information(self, "가챠 계산기", "SR 캐릭터는 가챠 계산기로 보낼 수 없습니다.")
            return
        if len(banners) > 1:
            QMessageBox.information(self, "가챠 계산기", "배너(한정/상시/명륜)가 같은 행끼리만 보낼 수 있습니다.")
            return
        need = sum(self._row_need(r) for r in rows)
        if need == 0:
            QMessageBox.information(self, "가챠 계산기", "선택한 항목은 더 필요한 장수가 없습니다.")
            return
        self.send_to_gacha(need, banners.pop())

    def _remove_selected(self):
        for row in self._selected_rows():
            self.store.remove_plan(*self._row_key(row))
        self._fill_table()
        self._fill_list()

    def _copy_text(self):
        self._note_timer.stop()
        self.store.save_note(self.note.toPlainText())
        info = {}
        for r in self._schedule():
            eta = r["eta"]
            info[r["key"]] = {"avg": r["avg"], "eta": f"예상 {eta}" if eta and eta != "-" else None}
        QGuiApplication.clipboard().setText(plans_to_text(self.store.plans(), self.note.toPlainText(), info))
