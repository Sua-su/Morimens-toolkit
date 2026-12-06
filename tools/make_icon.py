"""icon/icon.png → icon/icon.ico (exe·창 아이콘)

원본이 가로로 긴 그림이라 얼굴 중심으로 정사각형을 잘라낸 뒤
16~256px 여러 크기를 PNG로 담은 .ico를 만든다. (Pillow 없이 PySide6만 사용)

사용법: python tools/make_icon.py
"""
import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtGui import QGuiApplication, QImage

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "icon" / "icon.png"
OUT = ROOT / "icon" / "icon.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]
# 원본(2787x1905) 기준 얼굴 중심과 잘라낼 정사각형 한 변
CENTER = (1390, 1000)
SIDE = 1390


def png_bytes(img: QImage) -> bytes:
    buf = QByteArray()
    dev = QBuffer(buf)
    dev.open(QIODevice.WriteOnly)
    img.save(dev, "PNG")
    return bytes(buf)


def main() -> Path:
    src = QImage(str(SRC))
    if src.isNull():
        sys.exit(f"{SRC}를 읽을 수 없습니다.")
    side = min(SIDE, src.width(), src.height())
    x = max(0, min(CENTER[0] - side // 2, src.width() - side))
    y = max(0, min(CENTER[1] - side // 2, src.height() - side))
    square = src.copy(QRect(x, y, side, side))

    images = [
        png_bytes(square.scaled(s, s, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        for s in SIZES
    ]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = len(header) + 16 * len(images)
    entries = b""
    for s, data in zip(SIZES, images):
        dim = 0 if s >= 256 else s  # ICO 규격: 256은 0으로 표기
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    OUT.write_bytes(header + entries + b"".join(images))
    return OUT


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    path = main()
    print(f"{path} ({path.stat().st_size / 1024:.0f} KB)")
