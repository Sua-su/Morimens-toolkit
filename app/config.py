import os
import sys
from pathlib import Path

APP_NAME = "Morimens Toolkit"
MOSAG_UNIV_URL = "https://morimenz-kr.github.io/Morimens.Info.kr/index.html"

# 영역(계역) 기본 선택지. 콤보박스에서 직접 입력도 가능.
REALMS = ["혼돈", "심해", "혈육", "초차원"]


def resource_path(relative: str) -> Path:
    """PyInstaller(onefile) 실행 시에도 번들 리소스를 찾는다."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / relative


def user_dir() -> Path:
    root = Path(os.environ.get("APPDATA", Path.home())) / "MorimensToolkit"
    root.mkdir(parents=True, exist_ok=True)
    return root


def db_path() -> Path:
    return user_dir() / "toolkit.db"


def data_file(name: str) -> Path:
    """앱 안에서 갱신한 사용자 폴더 사본이 있으면 그것을, 없으면 번들 파일을 쓴다."""
    user_copy = user_dir() / name
    return user_copy if user_copy.exists() else resource_path(f"data/{name}")


def map_image(name: str) -> Path:
    """융재 맵 노드·타일 이미지 (예: 'node-boss'). 갱신 때 받은 사용자 폴더 사본을 먼저 찾는다."""
    user_copy = user_dir() / "map" / f"{name}.webp"
    return user_copy if user_copy.exists() else resource_path(f"data/map/{name}.webp")


RATES_PATH = resource_path("data/gacha_rates.json")
LINKS_PATH = resource_path("data/links.json")
REFERENCE_PATH = data_file("reference.json")
SEASON_PATH = data_file("season.json")
# 교환 코드는 앱 실행 중에도 새로고침되므로 경로를 매번 data_file("codes.json")로 구한다
REFERENCE_CREDIT = "캐릭터·명륜·융재 데이터 출처: 모사그 대학(Morimens.Info.kr) 기여자 · CC BY-NC-SA 4.0"

# 최대 돌파: 명함(0돌) 포함 16장 → 15돌. 현재 돌 -1 = 미보유
MAX_BREAKTHROUGH = 15
NOT_OWNED = -1
