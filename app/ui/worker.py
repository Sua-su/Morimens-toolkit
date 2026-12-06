"""네트워크 작업을 UI 스레드 밖에서 돌리는 작은 도우미."""
from PySide6.QtCore import QObject, QThread, Signal


class _Worker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.finished.emit(self.fn())
        except Exception as e:  # 네트워크·형식 오류를 그대로 사용자에게 보여준다
            self.failed.emit(str(e))


def run_in_thread(parent: QObject, fn, on_done, on_fail, on_cleanup=None) -> QThread:
    """fn()을 백그라운드에서 실행하고 결과를 UI 스레드의 on_done/on_fail로 넘긴다."""
    thread = QThread(parent)
    worker = _Worker(fn)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    worker.finished.connect(on_done)
    worker.failed.connect(on_fail)
    worker.finished.connect(thread.quit)
    worker.failed.connect(thread.quit)
    if on_cleanup:
        thread.finished.connect(on_cleanup)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    thread._worker = worker  # 스레드가 끝날 때까지 worker 참조 유지
    thread.start()
    return thread
