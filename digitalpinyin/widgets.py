"""Small, resolution-independent controls for the keypad and candidate window."""

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from .composition import PAGE, Composition

INK = "#242930"
ORANGE = "#FF6837"
PAPER = "#F0F0ED"
CENTER = Qt.AlignCenter


def face(size, weight=500):
    font = QFont(QApplication.font())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight(weight))
    return font


def rounded(p, rect, radius, color, border=None):
    p.setBrush(QColor(color) if isinstance(color, str) else color)
    p.setPen(QPen(QColor(border), 1) if border else Qt.NoPen)
    p.drawRoundedRect(QRectF(rect), radius, radius)


def label(p, rect, text, size, color, weight=500, align=CENTER):
    p.setPen(QColor(color))
    p.setFont(face(size, weight))
    p.drawText(QRectF(rect), align, text)


def icon_image(size, active=True):
    canvas = QPixmap(size, size)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    rounded(p, QRectF(0, 0, 64, 64), 15, "#272B30")
    for row in range(3):
        for col in range(3):
            bright = (row == col == 2) and active
            rounded(
                p, QRectF(11 + col * 15, 11 + row * 15, 12, 12), 3.6, ORANGE if bright else "#FAFAF8"
            )
    p.end()
    return canvas


def app_icon(active=True):
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        icon.addPixmap(icon_image(size, active))
    return icon


class Switch(QAbstractButton):
    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(62, 38)
        self.setAccessibleName("全局九键拼音")
        self.setToolTip("切换数字小键盘的全局输入模式")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        if self.hasFocus():
            rounded(p, QRectF(1, 1, 60, 36), 18, PAPER, "#D86037")
        rounded(p, QRectF(4, 4, 54, 30), 15, "#F6602F" if on else "#BABEC1")
        x = 31 if on else 7
        rounded(p, QRectF(x, 8, 24, 24), 12, "#25000000")
        rounded(p, QRectF(x, 7, 24, 24), 12, "#FFFFFF")
        p.end()


class Keycap(QAbstractButton):
    def __init__(self, key, name, hint, row_span=1):
        super().__init__()
        self.key = key
        self.name = name
        self.hint = hint
        self.setFixedHeight(row_span * 68 - 8)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{name} {hint}")
        self.setAttribute(Qt.WA_Hover)
        self._flash = QTimer(self, singleShot=True, interval=95)
        self._flash.timeout.connect(self.update)

    def set_hint(self, hint):
        if self.hint != hint:
            self.hint = hint
            self.setAccessibleName(f"{self.name} {hint}")
            self.update()

    def flash(self):
        self._flash.start()
        self.update()

    def sizeHint(self):
        return QSize(80, self.height())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        down = self.isDown() or self._flash.isActive()
        enter = self.key == "enter"
        number = self.key.isdigit()
        if enter:
            top, bottom, base, edge, fg, muted = (
                "#FF7D50",
                "#FF5C27",
                "#CC4214",
                "#E3521C",
                "white",
                "white",
            )
        elif number:
            top, bottom, base, edge, fg, muted = (
                "#FFFFFF",
                "#FCFCFB",
                "#D6D6D2",
                "#C9C9C6",
                INK,
                "#636A73",
            )
        else:
            top, bottom, base, edge, fg, muted = (
                "#E4E5E4",
                "#DADCDD",
                "#BBBDBF",
                "#B7BBBE",
                INK,
                "#50575F",
            )
        rect = QRectF(1, 1, self.width() - 2, self.height() - 3)
        rounded(p, rect.translated(0, 1), 12, "#16000000")
        rounded(p, rect, 12, base, edge)
        cap = rect.adjusted(0, 3 if down else 0, 0, -0.5 if down else -3.5)
        grad = QLinearGradient(cap.topLeft(), cap.bottomLeft())
        grad.setColorAt(0, QColor(top))
        grad.setColorAt(1, QColor(bottom))
        rounded(p, cap, 11, grad, ORANGE if self.hasFocus() else edge)
        if down or self.underMouse():
            rounded(p, cap, 11, "#22FF6C32" if down else "#0FFF6C32")
        mid = cap.center().y()
        title = QRectF(0, mid - 24, self.width(), 30)
        hint = QRectF(0, mid + 4, self.width(), 19)
        if self.key == "enter":
            # Geometric return arrow, independent of the installed symbol font.
            p.setPen(QPen(QColor("white"), 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            cx, y = round(cap.center().x()), round(mid - 8)
            p.drawLine(cx + 10, y - 10, cx + 10, y)
            p.drawLine(cx + 10, y, cx - 10, y)
            p.drawLine(cx - 10, y, cx - 4, y - 6)
            p.drawLine(cx - 10, y, cx - 4, y + 6)
        else:
            label(p, title, self.name, 16 if self.key == "escape" else 24, fg, 600 if number else 500)
        label(p, hint, self.hint, 12 if not enter else 14, muted, 600 if number or enter else 500)
        p.end()


class Display(QWidget):
    """Also used in a passive, non-activating overlay when typing elsewhere."""

    chosen = Signal(int)
    cleared = Signal()

    def __init__(self, overlay=False):
        super().__init__()
        self.overlay = overlay
        self.state = Composition()
        self.output = ""
        self.copied = QTimer(self, singleShot=True, interval=1100)
        self.copied.timeout.connect(self.update)
        self.setFixedHeight(96 if overlay else 120)
        self.setMouseTracking(True)
        self.setAccessibleName("候选词" if overlay else "试打区")

    def display(self, state, output=""):
        self.state = state
        self.output = output
        self.copied.stop()
        text = state.digits + " " + " ".join(item.text for item in state.visible)
        self.setAccessibleDescription((output + " " + text).strip())
        self.update()

    def _hit(self, pt):
        if self.state.active and pt.y() >= self.height() - 52:
            slot = int((pt.x() - 9) // ((self.width() - 18) / PAGE))
            if 0 <= slot < len(self.state.visible):
                return self.state.page_start + slot
        if pt.y() <= 42 and pt.x() >= self.width() - 43 and (self.output or self.state.active):
            return "clear"
        if pt.y() <= 42 and self.width() - 80 <= pt.x() < self.width() - 43 and self.output:
            return "copy"
        return None

    def mouseMoveEvent(self, event):
        item = self._hit(event.position())
        self.setCursor(Qt.PointingHandCursor if item is not None else Qt.ArrowCursor)
        tooltip = {"copy": "复制", "clear": "清空"}.get(item, "")
        if isinstance(item, int):
            choice = self.state.choices[item]
            tooltip = f"{choice.text}   {choice.pinyin}"
        self.setToolTip(tooltip)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        item = self._hit(event.position())
        if item == "clear":
            self.cleared.emit()
        elif item == "copy":
            QApplication.clipboard().setText(self.output)
            self.copied.start()
            self.update()
        elif isinstance(item, int):
            self.chosen.emit(item)

    def _output(self, p):
        w = self.width()
        if not self.output and not self.state.active:
            label(p, QRectF(18, 12, w - 36, 22), "试打区", 13, "#B5BDC4", 500, Qt.AlignVCenter)
            label(p, QRectF(18, 37, w - 36, 36), "点按下方小键盘", 22, "#FAFBFB", 600, Qt.AlignVCenter)
            label(
                p,
                QRectF(18, 78, w - 36, 26),
                "64486   →   回车   →   你好",
                15,
                "#FFAC89",
                500,
                Qt.AlignVCenter,
            )
            return
        if self.output:
            p.setFont(face(20 if self.state.active else 24))
            trimmed = p.fontMetrics().elidedText(self.output, Qt.ElideLeft, w - 106)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(17, 5, w - 106, 33 if self.state.active else 80), Qt.AlignVCenter, trimmed)
            p.setPen(QPen(QColor("#CED4D7"), 1.5))
            p.setBrush(Qt.NoBrush)
            if self.copied.isActive():
                p.drawLine(w - 69, 21, w - 64, 26)
                p.drawLine(w - 64, 26, w - 54, 16)
            else:
                p.drawRoundedRect(QRectF(w - 68, 13, 11, 13), 2, 2)
                p.setBrush(QColor(INK))
                p.drawRoundedRect(QRectF(w - 64, 17, 11, 13), 2, 2)
        elif self.state.active:
            label(p, QRectF(17, 9, w - 90, 24), "试打区", 13, "#B5BDC4", 500, Qt.AlignVCenter)
        p.setPen(QPen(QColor("#CED4D7"), 1.7, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(w - 29, 16, w - 19, 26)
        p.drawLine(w - 29, 26, w - 19, 16)
        if not self.state.active:
            label(
                p,
                QRectF(17, 77, w - 34, 28),
                "继续按数字键输入拼音",
                13,
                "#B5BDC4",
                500,
                Qt.AlignVCenter,
            )

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        rounded(p, self.rect(), 15, INK)
        if not self.overlay:
            self._output(p)
        state = self.state
        if state.active:
            choice = state.selected
            name = choice.pinyin if choice else "无候选，回车输入数字"
            if choice and len(choice.text) > (7 if self.overlay else 4):
                name = choice.text + "  " + name
            if choice and choice.consumed < len(state.digits):
                name += " · " + state.digits[choice.consumed :]
            page = f"{state.index // PAGE + 1}/{state.pages}" if state.pages > 1 else ""
            line = QRectF(16, h - 84, w - 32, 27)
            p.setFont(face(16))
            p.setPen(QColor("#FFAC89"))
            p.drawText(line, Qt.AlignVCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, w - 174))
            num = state.digits if len(state.digits) <= 10 else "…" + state.digits[-9:]
            label(
                p,
                line,
                (num + "   " + page).strip(),
                13,
                "#C3C9D0",
                500,
                Qt.AlignVCenter | Qt.AlignRight,
            )
            for i, candidate in enumerate(state.visible):
                width = (w - 18) / PAGE
                rect = QRectF(10 + i * width, h - 50, width - 2, 40)
                active = i + state.page_start == state.index
                if active:
                    rounded(p, rect, 9, ORANGE)
                size = min(20, max(13, int((width - 12) / len(candidate.text))))
                p.setFont(face(size, 600 if active else 500))
                p.setPen(QColor("#FFFFFF"))
                p.drawText(
                    rect,
                    CENTER,
                    p.fontMetrics().elidedText(candidate.text, Qt.ElideRight, int(width - 6)),
                )
        p.end()


class Overlay(Display):
    def __init__(self):
        super().__init__(overlay=True)
        self.setWindowFlags(
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowDoesNotAcceptFocus
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)

    def present(self, state):
        self.display(state)
        if not state.active:
            self.hide()
            return
        if not self.isVisible():
            screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
            area = screen.availableGeometry()
            self.setFixedWidth(min(580, area.width() - 20))
            self.move(area.center().x() - self.width() // 2, area.bottom() - self.height() - 34)
            self.show()
