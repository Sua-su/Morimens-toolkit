"""교환 코드(리딤 코드): 최신 목록 받아오기, 바로 복사, 입력한 코드 표시."""
from datetime import datetime, timezone

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from app import config
from app.codes import AVAILABLE, EXPIRED, KST, is_stale, load_codes, sort_codes
from app.db import Store
from app.reference_sync import sync_codes
from app.ui.worker import run_in_thread

COL_DONE, COL_CODE, COL_REWARD, COL_EXPIRY, COL_STATUS, COL_COPY = range(6)
STATUS_COLOR = {AVAILABLE: QColor("#43a047"), EXPIRED: QColor("#9e9e9e")}


def codes_path():
    return config.data_file("codes.json")


class CodesDialog(QDialog):
    def __init__(self, store: Store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("교환 코드")
        self.resize(820, 600)
        self._thread = None

        self.show_expired = QCheckBox("만료된 코드도 보기")
        self.show_expired.toggled.connect(self._fill)
        self.hide_done = QCheckBox("입력한 코드 숨기기")
        self.hide_done.toggled.connect(self._fill)
        self.refresh_btn = QPushButton("새로고침 (최신 코드 받기)")
        self.refresh_btn.clicked.connect(self.refresh)
        self.info = QLabel()
        top = QHBoxLayout()
        top.addWidget(self.show_expired)
        top.addWidget(self.hide_done)
        top.addStretch()
        top.addWidget(self.refresh_btn)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["입력함", "코드", "보상", "만료 (한국 시간)", "상태", ""])
        header = self.table.horizontalHeader()
        for col in (COL_DONE, COL_CODE, COL_EXPIRY, COL_STATUS, COL_COPY):
            header.setSectionResizeMode(col, QHeaderView.Interactive)  # 너비는 _fill에서 맞춤
        header.setSectionResizeMode(COL_REWARD, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.cellDoubleClicked.connect(lambda r, _: self._copy(self.table.item(r, COL_CODE).text()))
        self.table.itemChanged.connect(self._done_toggled)

        self.status = QLabel("코드를 더블클릭하거나 '복사'를 누르면 클립보드에 복사됩니다.")
        copy_all = QPushButton("사용 가능 + 아직 입력 안 한 코드 전부 복사")
        copy_all.clicked.connect(self._copy_all)
        close = QPushButton("닫기")
        close.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(copy_all)
        bottom.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.info)
        layout.addWidget(self.table, 1)
        layout.addLayout(bottom)

        self._load()
        if is_stale(self.fetched, datetime.now(timezone.utc)):
            self.refresh()

    # ---- 데이터 ----
    def _load(self):
        self.codes, self.fetched = load_codes(codes_path())
        self._fill()

    def refresh(self):
        if self._thread:
            return
        self.refresh_btn.setEnabled(False)
        self.info.setText("최신 교환 코드를 받는 중…")
        target = config.user_dir() / "codes.json"
        self._thread = run_in_thread(self, lambda: sync_codes(target), self._refreshed, self._refresh_failed,
                                     self._refresh_cleanup)

    def _refreshed(self, count):
        self._load()
        self.status.setText(f"새로고침 완료: 코드 {count}개")

    def _refresh_failed(self, error: str):
        self._fill()
        self.status.setText(f"새로고침 실패 (인터넷 연결 확인): {error[:80]}")

    def _refresh_cleanup(self):
        self._thread = None
        self.refresh_btn.setEnabled(True)

    # ---- 표 ----
    def _fill(self):
        now = datetime.now(timezone.utc)
        done = self.store.redeemed_codes()
        rows = [c for c in sort_codes(self.codes, now)
                if (self.show_expired.isChecked() or c.status(now) != EXPIRED)
                and not (self.hide_done.isChecked() and c.code in done)]
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for r, c in enumerate(rows):
            st = c.status(now)
            check = QTableWidgetItem()
            check.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
            check.setCheckState(Qt.Checked if c.code in done else Qt.Unchecked)
            check.setData(Qt.UserRole, c.code)
            self.table.setItem(r, COL_DONE, check)
            for col, text in ((COL_CODE, c.code), (COL_REWARD, c.reward), (COL_EXPIRY, c.expiry_text()),
                              (COL_STATUS, st)):
                item = QTableWidgetItem(text)
                if col == COL_CODE:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                if col == COL_STATUS and st in STATUS_COLOR:
                    item.setForeground(STATUS_COLOR[st])
                if c.code in done or st == EXPIRED:
                    item.setForeground(STATUS_COLOR[EXPIRED])
                self.table.setItem(r, col, item)
            btn = QPushButton("복사")
            btn.clicked.connect(lambda _, code=c.code: self._copy(code))
            cell = QWidget()
            lay = QHBoxLayout(cell)
            lay.setContentsMargins(4, 0, 4, 0)
            lay.addWidget(btn)
            self.table.setCellWidget(r, COL_COPY, cell)
        self.table.blockSignals(False)
        for col, extra in ((COL_DONE, 8), (COL_CODE, 24), (COL_EXPIRY, 16), (COL_STATUS, 16), (COL_COPY, 8)):
            self.table.resizeColumnToContents(col)
            self.table.setColumnWidth(col, self.table.columnWidth(col) + extra)

        avail = sum(1 for c in self.codes if c.status(now) == AVAILABLE)
        fetched = f"{self.fetched.astimezone(KST):%Y-%m-%d %H:%M}" if self.fetched else "-"
        self.info.setText(
            f"전체 {len(self.codes)}개 · 기한 내 사용 가능 {avail}개 · 입력함 {len(done & {c.code for c in self.codes})}개"
            f"  |  마지막 갱신: {fetched}  |  출처: 모사그 대학(Morimens.Info.kr)"
        )

    def _done_toggled(self, item: QTableWidgetItem):
        if item.column() != COL_DONE:
            return
        self.store.set_redeemed(item.data(Qt.UserRole), item.checkState() == Qt.Checked)
        self._fill()

    def _copy(self, code: str):
        QGuiApplication.clipboard().setText(code)
        self.status.setText(f"복사됨: {code}")

    def _copy_all(self):
        now = datetime.now(timezone.utc)
        done = self.store.redeemed_codes()
        codes = [c.code for c in sort_codes(self.codes, now) if c.status(now) != EXPIRED and c.code not in done]
        if not codes:
            self.status.setText("복사할 코드가 없습니다.")
            return
        QGuiApplication.clipboard().setText("\n".join(codes))
        self.status.setText(f"{len(codes)}개 코드를 줄바꿈으로 복사했습니다.")
