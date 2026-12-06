from datetime import datetime

from PySide6.QtCore import QThread, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from app import config, gacha
from app.db import Store
from app.reference import load_season
from app.reference_sync import sync_all
from app.ui.codes_dialog import CodesDialog
from app.ui.links_dialog import LinksDialog, fill_menu, load_links
from app.ui.tab_decks import DecksTab
from app.ui.tab_gacha import GachaTab
from app.ui.tab_plans import PlansTab
from app.ui.worker import run_in_thread


def sync_user_data() -> str:
    """참조 데이터·이번 융재(맵 이미지 포함)·교환 코드를 사용자 폴더에 갱신."""
    user = config.user_dir()
    return sync_all(user / "reference.json", user / "season.json", user / "codes.json",
                    map_dir=user / "map", bundled_map_dir=config.resource_path("data/map"))


class MainWindow(QMainWindow):
    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.setWindowTitle(config.APP_NAME)
        self.resize(1250, 780)

        cost, banners = gacha.load_rates(config.RATES_PATH, store.reference.standard_ssr_count)
        self.tabs = tabs = QTabWidget()
        self.gacha_tab = GachaTab(cost, banners, store)
        self.decks_tab = DecksTab(store, load_season(config.SEASON_PATH))
        self.plans_tab = PlansTab(store, self.gacha_tab, self.send_to_gacha)
        tabs.addTab(self.gacha_tab, "가챠 기대값 계산기")
        tabs.addTab(self.decks_tab, "융재용 덱리")
        tabs.addTab(self.plans_tab, "육성 메모 / 스케줄")

        self.links = load_links(config.LINKS_PATH)
        link = QPushButton("모사그 대학 바로가기")
        link.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(config.MOSAG_UNIV_URL)))
        all_links = QPushButton("링크 모음")
        all_links.clicked.connect(self.show_links)
        codes = QPushButton("🎟 교환 코드")
        codes.clicked.connect(self.show_codes)
        top = QHBoxLayout()
        top.addWidget(QLabel(f"<b>{config.APP_NAME}</b> — 망각전야 도우미"))
        top.addStretch()
        top.addWidget(codes)
        top.addWidget(all_links)
        top.addWidget(link)

        menu = self.menuBar().addMenu("데이터")
        self.sync_action = menu.addAction("참조 데이터 갱신 (캐릭터·명륜·이번 융재·교환 코드)", self.sync_reference)
        menu.addAction("교환 코드…", self.show_codes)
        menu.addSeparator()
        menu.addAction("백업 저장…", self.backup)
        menu.addAction("백업 불러오기…", self.restore)
        links_menu = self.menuBar().addMenu("링크")
        links_menu.addAction("링크 모음…", self.show_links)
        links_menu.addSeparator()
        fill_menu(links_menu, self.links)

        self.statusBar().showMessage(config.REFERENCE_CREDIT)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(top)
        layout.addWidget(tabs, 1)
        self.setCentralWidget(central)
        self._sync_thread: QThread | None = None

    def show_links(self):
        LinksDialog(self.links, self).exec()

    def show_codes(self):
        CodesDialog(self.store, self).exec()

    def send_to_gacha(self, copies: int, banner_key: str):
        self.gacha_tab.set_target(copies, banner_key)
        self.tabs.setCurrentWidget(self.gacha_tab)

    # ---- 데이터 메뉴 ----
    def sync_reference(self):
        if self._sync_thread:
            return
        self.sync_action.setEnabled(False)
        self.statusBar().showMessage("참조 데이터를 내려받는 중…")
        self._sync_thread = run_in_thread(self, sync_user_data, self._sync_done, self._sync_failed, self._sync_cleanup)

    def _sync_done(self, summary: str):
        QMessageBox.information(
            self, "참조 데이터 갱신",
            f"갱신했습니다.\n{summary}\n\n캐릭터·명륜·융재 정보는 프로그램을 다시 시작하면 적용됩니다."
            f" (교환 코드는 바로 반영)\n저장 위치: {config.user_dir()}")

    def _sync_failed(self, error: str):
        QMessageBox.warning(self, "참조 데이터 갱신 실패", f"내려받지 못했습니다. 인터넷 연결을 확인해 주세요.\n\n{error}")

    def _sync_cleanup(self):
        self._sync_thread = None
        self.sync_action.setEnabled(True)
        self.statusBar().showMessage(config.REFERENCE_CREDIT)

    def backup(self):
        default = config.user_dir() / f"morimens-toolkit-backup-{datetime.now():%Y%m%d-%H%M}.db"
        path, _ = QFileDialog.getSaveFileName(self, "백업 저장", str(default), "백업 파일 (*.db)")
        if not path:
            return
        self.store.backup_to(path)
        self.statusBar().showMessage(f"백업 저장: {path}", 5000)

    def restore(self):
        path, _ = QFileDialog.getOpenFileName(self, "백업 불러오기", str(config.user_dir()), "백업 파일 (*.db)")
        if not path:
            return
        if not Store.is_toolkit_db(path):
            QMessageBox.warning(self, "백업 불러오기", "Morimens Toolkit 백업 파일이 아닙니다.")
            return
        if QMessageBox.question(
            self, "백업 불러오기", "현재 저장된 덱·스케줄·메모·설정이 백업 내용으로 바뀝니다. 계속할까요?"
        ) != QMessageBox.Yes:
            return
        self.store.restore_from(path)
        self.refresh_all()
        self.statusBar().showMessage(f"백업 불러옴: {path}", 5000)

    def refresh_all(self):
        self.gacha_tab.reload()
        self.decks_tab.refresh_all()
        self.plans_tab.refresh()
