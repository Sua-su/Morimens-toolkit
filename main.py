import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import config
from app.db import Store
from app.reference import Reference
from app.ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setWindowIcon(QIcon(str(config.resource_path("icon/icon.ico"))))
    store = Store(config.db_path(), Reference.load(config.REFERENCE_PATH))
    window = MainWindow(store)
    window.show()
    code = app.exec()
    store.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
