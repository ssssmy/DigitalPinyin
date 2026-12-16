"""DigitalPinyin desktop window, tray and local practice keypad."""

import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .composition import Composer
from .controller import Controller
from .engine import Engine
from .keymap import LETTERS, PUNCTUATION_KEY
from .widgets import PAPER, Display, Keycap, Overlay, Switch, app_icon, face

# Keep each letter group in its phone position on a desktop keypad.
PUNCTUATION_HINT = "，。？！"
LAYOUT = [
    ("escape", "Esc", "取消", 0, 0, 1, 1),
    ("divide", "÷", "上页", 0, 1, 1, 1),
    ("multiply", "×", "下页", 0, 2, 1, 1),
    ("minus", "−", "上一个", 0, 3, 1, 1),
    *[
        (key, key, PUNCTUATION_HINT if key == PUNCTUATION_KEY else LETTERS[key], row, col, 1, 1)
        for row, keys in enumerate(("789", "456", "123"), start=1)
        for col, key in enumerate(keys)
    ],
    ("plus", "+", "下一个", 1, 3, 2, 1),
    ("enter", "回车", "确认", 3, 3, 2, 1),
    ("0", "0", "空格", 4, 0, 1, 2),
    ("decimal", ".", "退格", 4, 2, 1, 1),
]
PRACTICE_KEYS = {
    Qt.Key_Plus: "plus",
    Qt.Key_Minus: "minus",
    Qt.Key_Asterisk: "multiply",
    Qt.Key_Slash: "divide",
    Qt.Key_Period: "decimal",
    Qt.Key_Backspace: "decimal",
    Qt.Key_Return: "enter",
    Qt.Key_Enter: "enter",
    Qt.Key_Space: "0",
    Qt.Key_Escape: "escape",
}


class Window(QWidget):
    def __init__(self, controller, engine, *, use_tray=True):
        super().__init__()
        self.control = controller
        self.practice = Composer(engine)
        self.output = ""
        self.overlay = Overlay()
        controller.preview.connect(self.overlay.present)
        controller.switched.connect(self.switched)
        self.setWindowTitle("DigitalPinyin")
        self.setWindowIcon(app_icon())
        self.setStyleSheet(f"Window {{background-color: {PAPER};}} QLabel {{color: #242930;}}")
        self.setFocusPolicy(Qt.StrongFocus)
        body = QVBoxLayout(self)
        body.setContentsMargins(22, 21, 22, 21)
        body.setSpacing(0)
        header = QHBoxLayout()
        header.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(46, 46))
        header.addWidget(logo)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("九键拼音")
        title.setFont(face(22, 600))
        titles.addWidget(title)
        self.status = QLabel()
        self.status.setFont(face(13))
        titles.addWidget(self.status)
        header.addLayout(titles, 1)
        self.switch = Switch()
        self.switch.clicked.connect(controller.set_enabled)
        header.addWidget(self.switch)
        body.addLayout(header)
        self.notice = QWidget()
        self.notice.setFixedWidth(370)
        message = QHBoxLayout(self.notice)
        message.setContentsMargins(0, 10, 0, 0)
        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setTextFormat(Qt.PlainText)
        self.problem.setFont(face(13))
        self.problem.setStyleSheet("color: #A33C16;")
        message.addWidget(self.problem, 1)
        if sys.platform == "darwin":
            self.settings = QPushButton("打开设置")
            self.settings.clicked.connect(
                lambda: QDesktopServices.openUrl(
                    QUrl("x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility")
                )
            )
            message.addWidget(self.settings)
        body.addWidget(self.notice)
        body.addSpacing(19)
        self.display = Display()
        self.display.setFixedWidth(370)
        self.display.cleared.connect(self.clear)
        self.display.chosen.connect(self.choose)
        body.addWidget(self.display)
        body.addSpacing(16)
        pad = QGridLayout()
        pad.setSpacing(8)
        self.keys = {}
        for key, name, hint, row, col, rows, cols in LAYOUT:
            button = Keycap(key, name, hint, rows)
            button.clicked.connect(lambda checked=False, k=key: self.press(k))
            pad.addWidget(button, row, col, rows, cols)
            self.keys[key] = button
        for col in range(4):
            pad.setColumnStretch(col, 1)
        body.addLayout(pad)
        body.setSizeConstraint(QVBoxLayout.SetFixedSize)
        self.tray = None
        if use_tray and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self)
            self.menu = QMenu(self)
            self.menu.addAction("打开九键拼音", self.reveal)
            self.toggle_action = self.menu.addAction("开启全局拼音", self.toggle)
            self.menu.addSeparator()
            self.menu.addAction("退出", QApplication.quit)
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self.tray_clicked)
        self.switched(False, "")
        if self.tray:
            self.tray.show()
        self.setFocus()

    def tray_clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) and sys.platform != "darwin":
            self.reveal()

    def toggle(self):
        self.control.set_enabled(not self.control.enabled)

    def switched(self, enabled, error):
        self.switch.setChecked(enabled)
        self.status.setText("已开启 · 全局拼音输入" if enabled else "已关闭 · 小键盘输入数字")
        self.status.setStyleSheet("color: #207653;" if enabled else "color: #666C74;")
        self.problem.setText(error)
        self.notice.setVisible(bool(error))
        if self.tray:
            self.tray.setIcon(app_icon(enabled))
            self.tray.setToolTip("九键拼音 · " + ("已开启" if enabled else "已关闭"))
            self.toggle_action.setText("关闭全局拼音" if enabled else "开启全局拼音")
        if error:
            self.reveal()

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.control.enabled and self.tray:
            self.hide()
            event.ignore()
        else:
            event.accept()
            QApplication.quit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.ActivationChange:
            self.control.focus_changed(self.isActiveWindow())

    def _refresh(self, text=""):
        self.output = (self.output + text)[-4096:]
        self.display.display(self.practice.state, self.output)
        self.keys[PUNCTUATION_KEY].set_hint("换拼音" if self.practice.state.digits else PUNCTUATION_HINT)
        self.keys["0"].set_hint("确认" if self.practice.state.active else "空格")

    def clear(self):
        self.practice.reset()
        self.output = ""
        self._refresh()

    def choose(self, index):
        self._refresh(self.practice.choose(index))

    def press(self, key):
        self.setFocus()
        self.keys[key].flash()
        if key == "decimal" and not self.practice.state.active:
            self.output = self.output[:-1]
        self._refresh(self.practice.press(key) or "")

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.Copy) and self.output:
            QApplication.clipboard().setText(self.output)
            return
        if not event.modifiers() & ~Qt.KeypadModifier:
            code = event.key()
            key = str(code - Qt.Key_0) if Qt.Key_0 <= code <= Qt.Key_9 else PRACTICE_KEYS.get(code)
            if key:
                self.press(key)
                return
        super().keyPressEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("DigitalPinyin")
    app.setApplicationDisplayName("九键拼音")
    app.setWindowIcon(app_icon())
    if "--self-test" in sys.argv:
        # Check the frozen GUI, dictionary and platform imports without tapping any keys.
        from .platforms import create_backend

        engine = Engine()
        controller = Controller(engine)
        backend = create_backend(controller.handle, lambda _: None)
        window = Window(controller, engine, use_tray=False)
        for key in "64486":
            window.press(key)
        window.press("enter")
        if sys.platform == "linux":
            from .platforms import ibus

            if not Path(ibus.__file__).with_name("ibus_engine.py").is_file():
                return 2
        return int(not backend or window.output != "你好" or window.grab().isNull())
    location = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    location.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(location / "DigitalPinyin.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None, "九键拼音", "九键拼音已在运行，请从系统托盘或菜单栏打开。")
        return 0
    engine = Engine()
    controller = Controller(engine)
    window = Window(controller, engine)
    app.aboutToQuit.connect(lambda: controller.set_enabled(False))
    window.show()
    return app.exec()
