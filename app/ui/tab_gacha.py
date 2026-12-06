from datetime import date

from PySide6.QtCore import QDate, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from app import gacha
from app.db import Store
from app.income import Income, date_for_pulls, pulls_on, resources_on

# 천장을 공유하는 배너 계열 (뽑기 기록·천장 상태 저장 단위)
PITY_FAMILY = {"standard_specific": "standard"}
INCOME_FIELDS = ("daily_stones", "weekly_stones", "monthly_stones", "monthly_tickets")


def eta_text(eta: date | None, today: date) -> str:
    if eta is None:
        return "3년+"
    if eta <= today:
        return "지금 가능"
    return f"{eta:%Y-%m-%d} ({(eta - today).days}일 후)"


class GachaTab(QWidget):
    resources_changed = Signal(int)  # 현재 가능한 뽑기 수 (수입 설정 변경 때도 발생)

    def __init__(self, cost_per_pull: int, banners: dict[str, gacha.Banner], store: Store):
        super().__init__()
        self.cost = cost_per_pull
        self.banners = banners
        self.store = store
        self._loading = True

        # ---- 입력 ----
        self.banner_box = QComboBox()
        for key, b in banners.items():
            self.banner_box.addItem(b.label, key)
        self.stones = self._spin(0, 10_000_000, step=200, suffix=" 돌")
        self.tickets = self._spin(0, 10_000, suffix=" 장")
        self.pity = self._spin(0, 29, suffix=" 회")
        self.losses = self._spin(0, 2, suffix=" 회")
        self.copies = self._spin(1, 99, suffix=" 장")

        form = QFormLayout()
        form.addRow("배너", self.banner_box)
        form.addRow("보유 돌", self.stones)
        form.addRow(f"가챠권 (1장 = {cost_per_pull}돌 = 1뽑)", self.tickets)
        form.addRow("현재 천장 카운트 (마지막 SSR 이후 뽑기 수)", self.pity)
        form.addRow("직전 연속 픽뚫 횟수", self.losses)
        form.addRow("목표 픽업 장수", self.copies)
        inputs = QGroupBox("입력")
        inputs.setLayout(form)

        # ---- 뽑기 기록 ----
        self.btn_miss1 = QPushButton("꽝 +1")
        self.btn_miss5 = QPushButton("꽝 +5")
        self.btn_pickup = QPushButton("픽업 획득")
        self.btn_lose = QPushButton("픽뚫 (다른 SSR)")
        self.btn_undo = QPushButton("되돌리기")
        self.btn_reset = QPushButton("초기화")
        self.deduct = QCheckBox("뽑은 만큼 가챠권 → 돌 순서로 차감")
        self.deduct.setChecked(True)
        self.log_label = QLabel()
        self.btn_miss1.clicked.connect(lambda: self._record("miss", 1))
        self.btn_miss5.clicked.connect(lambda: self._record("miss", 5))
        self.btn_pickup.clicked.connect(lambda: self._record("pickup", 1))
        self.btn_lose.clicked.connect(lambda: self._record("lose", 1))
        self.btn_undo.clicked.connect(self._undo)
        self.btn_reset.clicked.connect(self._reset_log)
        grid = QGridLayout()
        buttons = (self.btn_miss1, self.btn_miss5, self.btn_pickup, self.btn_lose, self.btn_undo, self.btn_reset)
        for col, btn in enumerate(buttons):
            grid.addWidget(btn, 0, col)
        grid.addWidget(self.deduct, 1, 0, 1, 3)
        grid.addWidget(self.log_label, 1, 3, 1, 3)
        log_box = QGroupBox("뽑기 기록 (누르면 천장·픽뚫이 자동 갱신)")
        log_box.setLayout(grid)

        # ---- 재화 수입 예측 ----
        self.income_spins = {
            "daily_stones": self._spin(0, 100_000, step=10, suffix=" 돌"),
            "weekly_stones": self._spin(0, 1_000_000, step=100, suffix=" 돌"),
            "monthly_stones": self._spin(0, 10_000_000, step=100, suffix=" 돌"),
            "monthly_tickets": self._spin(0, 1_000, suffix=" 장"),
        }
        self.target_date = QDateEdit(QDate.currentDate().addDays(30))
        self.target_date.setCalendarPopup(True)
        self.target_date.setDisplayFormat("yyyy-MM-dd")
        self.target_date.setMinimumDate(QDate.currentDate())
        self.income_result = QLabel()
        self.income_result.setTextFormat(Qt.RichText)
        self.income_result.setWordWrap(True)
        inc_form = QFormLayout()
        row = QHBoxLayout()
        row.addWidget(QLabel("일일"))
        row.addWidget(self.income_spins["daily_stones"])
        row.addWidget(QLabel("주간(월요일)"))
        row.addWidget(self.income_spins["weekly_stones"])
        inc_form.addRow(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("월간(1일, 월정액 등)"))
        row.addWidget(self.income_spins["monthly_stones"])
        row.addWidget(self.income_spins["monthly_tickets"])
        inc_form.addRow(row)
        inc_form.addRow("목표 날짜", self.target_date)
        inc_form.addRow(self.income_result)
        income_box = QGroupBox("재화 수입 예측")
        income_box.setLayout(inc_form)

        # ---- 결과 ----
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.RichText)
        self.summary.setWordWrap(True)
        self.summary.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.summary.setTextInteractionFlags(Qt.TextSelectableByMouse)
        result = QGroupBox("결과")
        QVBoxLayout(result).addWidget(self.summary)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["뽑기 수", "필요 돌", "누적 획득 확률"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)

        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        for w in (inputs, log_box, income_box, result):
            ll.addWidget(w)
        ll.addStretch()
        scroll = QScrollArea()
        scroll.setWidget(left)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        layout = QHBoxLayout(self)
        layout.addWidget(scroll, 3)
        layout.addWidget(self.table, 2)

        self._load_settings()
        for w in (self.stones, self.tickets, self.copies):
            w.valueChanged.connect(self._inputs_changed)
        for w in (self.pity, self.losses):
            w.valueChanged.connect(self._pity_changed)
        for w in self.income_spins.values():
            w.valueChanged.connect(self._income_changed)
        self.target_date.dateChanged.connect(self.recalc)
        self.banner_box.currentIndexChanged.connect(self._banner_changed)
        self._loading = False
        self._banner_changed()

    @staticmethod
    def _spin(lo, hi, step=1, suffix=""):
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setSuffix(suffix)
        s.setGroupSeparatorShown(True)
        return s

    # ---- 저장 ----
    def _load_settings(self):
        st = self.store
        self.stones.setValue(st.get_int("gacha.stones"))
        self.tickets.setValue(st.get_int("gacha.tickets"))
        self.copies.setValue(max(1, st.get_int("gacha.copies", 1)))
        idx = self.banner_box.findData(st.get_setting("gacha.banner", "limited_char"))
        self.banner_box.setCurrentIndex(max(0, idx))
        for key, spin in self.income_spins.items():
            spin.setValue(st.get_int(f"income.{key}"))

    def _family(self) -> str:
        key = self.banner_box.currentData()
        return PITY_FAMILY.get(key, key)

    def _inputs_changed(self):
        if not self._loading:
            self.store.set_setting("gacha.stones", self.stones.value())
            self.store.set_setting("gacha.tickets", self.tickets.value())
            self.store.set_setting("gacha.copies", self.copies.value())
        self.recalc()

    def _pity_changed(self):
        if not self._loading:
            fam = self._family()
            self.store.set_setting(f"pity.{fam}", self.pity.value())
            self.store.set_setting(f"losses.{fam}", self.losses.value())
        self.recalc()

    def _income_changed(self):
        if not self._loading:
            for key, spin in self.income_spins.items():
                self.store.set_setting(f"income.{key}", spin.value())
        self.recalc()

    # ---- 외부(육성 스케줄)에서 쓰는 값 ----
    def available_pulls(self) -> int:
        return gacha.pulls_available(self.stones.value(), self.tickets.value(), self.cost)

    def income(self) -> Income:
        return Income(**{k: self.income_spins[k].value() for k in INCOME_FIELDS})

    def eta_for(self, goal_pulls: float) -> str:
        """goal_pulls 뽑이 모이는 날짜 문구 (수입 미입력 시 '-')."""
        today = date.today()
        if goal_pulls <= self.available_pulls():
            return "지금 가능"
        inc = self.income()
        if inc.empty:
            return "-"
        return eta_text(date_for_pulls(goal_pulls, today, self.stones.value(), self.tickets.value(),
                                       inc, self.cost), today)

    def avg_pulls_per_copy(self, banner_key: str) -> float:
        """천장/픽뚫이 초기화된 상태에서 픽업 1장당 평균 뽑기 수."""
        return gacha.expected(gacha.single_dist(self.banners[banner_key]))

    def set_target(self, copies: int, banner_key: str):
        """육성 메모에서 필요 장수를 넘겨받는다."""
        idx = self.banner_box.findData(banner_key)
        if idx >= 0:
            self.banner_box.setCurrentIndex(idx)
        self.copies.setValue(max(1, min(copies, self.copies.maximum())))

    # ---- 배너 / 뽑기 기록 ----
    def _banner(self) -> gacha.Banner:
        return self.banners[self.banner_box.currentData()]

    def _banner_changed(self):
        b = self._banner()
        fam = self._family()
        self._loading = True
        self.pity.setMaximum(b.hard_pity - 1)
        self.losses.setMaximum(b.loss_limit)
        self.losses.setEnabled(b.loss_limit > 0)
        self.pity.setValue(self.store.get_int(f"pity.{fam}"))
        self.losses.setValue(min(self.store.get_int(f"losses.{fam}"), b.loss_limit))
        self.store.set_setting("gacha.banner", self.banner_box.currentData())
        self._loading = False
        self.btn_lose.setEnabled(b.pickup_rate < 1)
        self.btn_pickup.setText("SSR 획득" if b.pickup_rate >= 1 else "픽업 획득")
        self._update_log_label()
        self.recalc()

    def _record(self, result: str, count: int):
        b = self._banner()
        prev = (self.pity.value(), self.losses.value())
        pity, losses = prev
        if result == "miss":
            for _ in range(count):
                pity, losses = gacha.apply_pull(b, pity, losses, "miss")
        else:
            pity, losses = gacha.apply_pull(b, pity, losses, result)
        spent_t = spent_s = 0
        if self.deduct.isChecked():
            spent_t = min(count, self.tickets.value())
            spent_s = min((count - spent_t) * self.cost, self.stones.value() // self.cost * self.cost)
            self.tickets.setValue(self.tickets.value() - spent_t)
            self.stones.setValue(self.stones.value() - spent_s)
        self.store.log_pull(self._family(), result, count, *prev, spent_stones=spent_s, spent_tickets=spent_t)
        self.pity.setValue(pity)
        self.losses.setValue(losses)
        self._update_log_label()

    def _undo(self):
        last = self.store.pop_pull(self._family())
        if not last:
            return
        self.pity.setValue(last["prev_pity"])
        self.losses.setValue(last["prev_losses"])
        self.tickets.setValue(self.tickets.value() + last["spent_tickets"])
        self.stones.setValue(self.stones.value() + last["spent_stones"])
        self._update_log_label()

    def _reset_log(self):
        """이 배너 계열의 기록을 지우고 천장·픽뚫을 0으로. 이미 차감한 돌·가챠권은 그대로 둔다."""
        label = self.banner_box.currentText()
        if QMessageBox.question(
            self, "뽑기 기록 초기화",
            f"'{label}' 배너의 뽑기 기록을 모두 지우고 천장·픽뚫을 0으로 되돌릴까요?\n"
            "(이미 차감한 돌·가챠권은 돌려받지 않습니다)",
        ) != QMessageBox.Yes:
            return
        self.store.clear_pulls(self._family())
        self.pity.setValue(0)
        self.losses.setValue(0)
        self._update_log_label()

    def _update_log_label(self):
        st = self.store.pull_stats(self._family())
        self.log_label.setText(
            f"기록: 총 {st['total']:,}뽑 · 픽업 {st['pickups']} · 픽뚫 {st['losses']}" if st["total"] else "기록 없음")

    # ---- 계산 ----
    def recalc(self):
        if self._loading:
            return
        b = self._banner()
        copies = self.copies.value()
        dist = gacha.multi_dist(b, copies, self.pity.value(), self.losses.value())
        have = self.available_pulls()
        self.resources_changed.emit(have)
        ev = gacha.expected(dist)
        p_have = gacha.prob_within(dist, have)
        p50 = gacha.pulls_for_prob(dist, 0.5)
        p90 = gacha.pulls_for_prob(dist, 0.9)
        limit = gacha.worst_case(dist) if b.guaranteed else gacha.pulls_for_prob(dist, 0.999)
        short_ev = max(0, round(ev) - have) * self.cost
        target = "SSR" if b.pickup_rate >= 1 else ("특정 SSR" if not b.guaranteed else "픽업")

        def pulls(n):
            return f"<b>{n:,}뽑</b> ({n * self.cost:,}돌)"

        if b.guaranteed:
            worst_line = f"최악(천장): {pulls(limit)}<br><br>"
            short_line = (f"기대값까지 부족한 돌: {short_ev:,}돌 / "
                          f"천장까지 부족한 돌: {max(0, limit - have) * self.cost:,}돌<br><br>")
            rule = (f" · 픽업 {b.pickup_rate * 100:.1f}% · {b.max_losses}회 픽뚫 후 확정"
                    if b.max_losses else "")
        else:
            worst_line = f"최악: <b>천장 없음</b> (99.9% 확률: {pulls(limit)})<br><br>"
            short_line = f"기대값까지 부족한 돌: {short_ev:,}돌<br><br>"
            rule = f" · 특정 캐릭터 1/{round(1 / b.pickup_rate)} (픽업 보장 없음)"

        self.summary.setText(
            f"현재 가능한 뽑기: {pulls(have)}<br><br>"
            f"{target} {copies}장 <b>기대값(평균)</b>: <b>{ev:,.1f}뽑</b> ({ev * self.cost:,.0f}돌)<br>"
            f"50% 확률로 얻는 데 필요한 뽑기: {pulls(p50)}<br>"
            f"90% 확률로 얻는 데 필요한 뽑기: {pulls(p90)}<br>"
            + worst_line +
            f"현재 자원으로 획득 확률: <b style='font-size:15pt'>{p_have * 100:.1f}%</b><br>"
            + short_line +
            f"<span style='color:gray'>SSR {b.ssr_rate * 100:.2f}% · {b.hard_pity}회 SSR 천장{rule}</span>"
        )
        self._update_income(ev, p90)

        c = gacha.cdf(dist)
        # 표가 30줄 안팎이 되도록 간격을 10, 20, 50, 100, ... 중에서 고른다
        steps = (10, 20, 50, 100, 200, 500, 1000, 2000, 5000)
        step = next((s for s in steps if limit / s <= 30), steps[-1])
        rows = sorted(set(range(step, limit + 1, step)) | {have, round(ev), p50, p90, limit} - {0})
        rows = [n for n in rows if n <= limit]
        self.table.setRowCount(len(rows))
        for r, n in enumerate(rows):
            for col, text in enumerate((f"{n:,}", f"{n * self.cost:,}", f"{c[n] * 100:.1f}%")):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignCenter)
                if n == have:
                    item.setBackground(Qt.yellow)
                    item.setForeground(Qt.black)
                self.table.setItem(r, col, item)

    def _update_income(self, ev: float, p90: int):
        inc = self.income()
        today = date.today()
        target = self.target_date.date().toPython()
        stones, tickets = self.stones.value(), self.tickets.value()
        s, t = resources_on(target, today, stones, tickets, inc)
        on_target = pulls_on(target, today, stones, tickets, inc, self.cost)
        lines = [f"{target:%Y-%m-%d}까지 모이는 뽑기: <b>{on_target:,}뽑</b> (돌 {s:,} · 가챠권 {t:,})"]
        if inc.empty:
            lines.append("<span style='color:gray'>수입을 입력하면 달성 예상일을 계산합니다.</span>")
        else:
            for label, goal in (("기대값", ev), ("90% 확률", p90)):
                eta = date_for_pulls(goal, today, stones, tickets, inc, self.cost)
                lines.append(f"{label}({goal:,.0f}뽑) 도달: <b>{eta_text(eta, today)}</b>")
        self.income_result.setText("<br>".join(lines))

    def reload(self):
        """백업 불러오기 후 저장값 다시 읽기."""
        self._loading = True
        self._load_settings()
        self._loading = False
        self._banner_changed()
