"""공유용 zip 만들기: dist/MorimensToolkit-YYYYMMDD.zip

안에 들어가는 파일:
- MorimensToolkit.exe
- 라이선스 및 안내.txt  (NOTICE.txt를 메모장에서 잘 열리도록 UTF-8 BOM + CRLF로)

사용법: build.ps1로 exe를 만든 뒤  python tools/package.py
"""
import sys
import zipfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXE = ROOT / "dist" / "MorimensToolkit.exe"
NOTICE = ROOT / "NOTICE.txt"
NOTICE_NAME = "라이선스 및 안내.txt"


def main() -> Path:
    if not EXE.exists():
        sys.exit("dist/MorimensToolkit.exe가 없습니다. 먼저 build.ps1을 실행하세요.")
    out = ROOT / "dist" / f"MorimensToolkit-{date.today():%Y%m%d}.zip"
    notice = NOTICE.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
    # 파이썬 zipfile은 한글 파일명에 UTF-8 플래그를 붙여 윈도우 탐색기에서도 이름이 깨지지 않는다
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(EXE, EXE.name)
        zf.writestr(NOTICE_NAME, "﻿" + notice)
    return out


if __name__ == "__main__":
    path = main()
    print(f"{path} ({path.stat().st_size / 1024 / 1024:.1f} MB)")
