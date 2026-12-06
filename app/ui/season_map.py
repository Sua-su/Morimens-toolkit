"""융재금구 웨이브 맵: 육각 격자 노드 배치를 원본 사이트(Morimens.Info.kr)처럼 눕힌 타일로 그린다."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from app import config

# 원본 사이트와 같은 비율: 타일 108×81, 가로 간격 99.36, 세로 간격 60.48 (짝수 행은 반 칸 오른쪽)
STEP_X, STEP_Y = 99.36, 60.48
TILE_W, TILE_H = 108.0, 81.0
ICON = 46.0
PAD = 12.0
MAX_SCALE = 1.2

BG = QColor("#1c2026")
BORDER = {"combat": QColor("#26c6da"), "elite": QColor("#ffa726"), "boss": QColor("#ef5350")}
BOSS_TINT = QColor("#ff6e6e")


def layout_nodes(nodes: list[dict]) -> list[dict]:
    """노드에 타일 단위 x·y를 붙인다. 원본 사이트처럼 시작 노드 없이 전투 1개뿐이면 그 전투만 보인다."""
    if not nodes:
        return []
    combats = [n for n in nodes if n.get("kind") == "combat"]
    if not any(n.get("kind") == "start" for n in nodes) and len(combats) == 1:
        nodes = combats

    def col(n):
        return n["column"] + (0.5 if n["row"] % 2 == 0 else 0)

    min_x = min(col(n) for n in nodes)
    min_y = min(n["row"] for n in nodes)
    placed = [{**n, "x": col(n) - min_x, "y": n["row"] - min_y} for n in nodes]
    return sorted(placed, key=lambda n: (n["y"], n["x"]))  # 위 → 아래로 그려야 아래 타일이 위를 덮는다


def _border_kind(node: dict) -> str | None:
    if node.get("kind") != "combat":
        return None
    return node.get("icon") if node.get("icon") in ("boss", "elite") else "combat"


class SeasonMap(QWidget):
    def __init__(self):
        super().__init__()
        self.nodes: list[dict] = []
        self._pixmaps: dict[str, QPixmap | None] = {}
        self.setMouseTracking(True)
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_nodes(self, nodes: list[dict]):
        self.nodes = layout_nodes(nodes)
        self.updateGeometry()
        self.update()

    # ---- 크기 ----
    def _natural(self) -> tuple[float, float]:
        if not self.nodes:
            return 1.0, 1.0
        w = max(n["x"] for n in self.nodes) * STEP_X + TILE_W + PAD * 2
        h = max(n["y"] for n in self.nodes) * STEP_Y + TILE_H + PAD * 2
        return w, h

    def sizeHint(self) -> QSize:
        w, h = self._natural()
        return QSize(int(w), int(h)) if self.nodes else QSize(400, 120)

    def _transform(self) -> tuple[float, float, float]:
        """(배율, x 오프셋, y 오프셋): 위젯 안에 맵 전체가 들어가도록 가운데 맞춤."""
        w, h = self._natural()
        scale = min(self.width() / w, self.height() / h, MAX_SCALE)
        return scale, (self.width() - w * scale) / 2, (self.height() - h * scale) / 2

    def _tile_rect(self, node: dict) -> QRectF:
        return QRectF(PAD + node["x"] * STEP_X, PAD + node["y"] * STEP_Y, TILE_W, TILE_H)

    # ---- 그리기 ----
    def _pixmap(self, name: str) -> QPixmap | None:
        if name not in self._pixmaps:
            pix = QPixmap(str(config.map_image(name)))
            self._pixmaps[name] = None if pix.isNull() else pix
        return self._pixmaps[name]

    @staticmethod
    def _hex(rect: QRectF, inset: float = 0.0) -> QPolygonF:
        """타일 이미지 속 육각형 윤곽 (돌 타일은 가로 폭의 약 88%를 차지한다)."""
        cx, hw, q = rect.center().x(), rect.width() * 0.44 - inset, rect.height() / 4
        top, bottom = rect.top() + inset, rect.bottom() - inset
        return QPolygonF([
            QPointF(cx, top), QPointF(cx + hw, top + q), QPointF(cx + hw, bottom - q),
            QPointF(cx, bottom), QPointF(cx - hw, bottom - q), QPointF(cx - hw, top + q),
        ])

    @staticmethod
    def _tinted(pix: QPixmap, color: QColor) -> QPixmap:
        out = QPixmap(pix.size())
        out.fill(Qt.GlobalColor.transparent)
        p = QPainter(out)
        p.drawPixmap(0, 0, pix)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(out.rect(), color)
        p.end()
        return out

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), BG)
        if not self.nodes:
            p.setPen(QColor("#9e9e9e"))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "이 웨이브의 맵 정보가 없습니다.\n메뉴의 '데이터 → 참조 데이터 갱신'으로 받아오세요.")
            return
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        scale, ox, oy = self._transform()
        p.translate(ox, oy)
        p.scale(scale, scale)
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)

        for node in self.nodes:
            rect = self._tile_rect(node)
            hex_path = QPainterPath()
            hex_path.addPolygon(self._hex(rect))
            texture = self._pixmap(f"tile-{node['texture']}") if node.get("texture") else None
            tile = texture or self._pixmap("tile-stone")
            if tile:
                # 바닥 텍스처(독가스·불안정한 바닥)는 사각 이미지라 육각형으로 잘라 그린다
                p.save()
                if texture:
                    p.setClipPath(hex_path)
                p.drawPixmap(rect, tile, QRectF(tile.rect()))
                p.restore()
            else:
                p.fillPath(hex_path, QColor("#555b63"))

            border = _border_kind(node)
            if border:
                p.setPen(QPen(BORDER[border], 2.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolygon(self._hex(rect, 1.5))

            icon = self._pixmap(f"node-{node['icon']}") if node.get("icon") else None
            label = "" if node.get("texture") else node.get("label", "")
            if icon:
                if node.get("icon") == "boss":
                    icon = self._tinted(icon, BOSS_TINT)
                icon_rect = QRectF(rect.center().x() - ICON / 2, rect.top() + 6, ICON, ICON)
                p.drawPixmap(icon_rect, icon, QRectF(icon.rect()))
                text_rect = QRectF(rect.left(), rect.top() + 6 + ICON - 4, rect.width(), 20)
            else:
                text_rect = rect
            if label:
                flags = Qt.AlignmentFlag.AlignCenter
                p.setPen(QColor(0, 0, 0, 200))
                p.drawText(text_rect.translated(1, 1), flags, label)
                p.setPen(QColor("#ffffff") if node.get("kind") != "normal" else QColor("#c8ccd2"))
                p.drawText(text_rect, flags, label)

    # ---- 툴팁 ----
    def _node_at(self, pos) -> dict | None:
        if not self.nodes:
            return None
        scale, ox, oy = self._transform()
        x, y = (pos.x() - ox) / scale, (pos.y() - oy) / scale
        for node in reversed(self.nodes):  # 나중에 그린(위에 보이는) 타일부터
            if self._hex(self._tile_rect(node)).containsPoint(QPointF(x, y), Qt.FillRule.OddEvenFill):
                return node
        return None

    def mouseMoveEvent(self, event):
        node = self._node_at(event.position())
        if node:
            QToolTip.showText(event.globalPosition().toPoint(), node.get("label", ""), self)
        else:
            QToolTip.hideText()
