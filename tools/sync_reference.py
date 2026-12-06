"""번들 참조 데이터(data/reference.json, season.json, codes.json, map/*.webp)를 갱신한다.

데이터 출처: Morimens.Info.kr 기여자 (CC BY-NC-SA 4.0)
https://github.com/Morimenz-kr/Morimens.Info.kr

사용법: python tools/sync_reference.py
(앱 안의 "데이터 → 참조 데이터 갱신"은 같은 로직으로 사용자 폴더에 저장한다.)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.reference_sync import sync_all  # noqa: E402

if __name__ == "__main__":
    data = ROOT / "data"
    print(sync_all(data / "reference.json", data / "season.json", data / "codes.json", map_dir=data / "map"))
