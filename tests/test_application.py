import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from digitalpinyin.app import Window
from digitalpinyin.composition import MAX_DIGITS, Composer
from digitalpinyin.controller import Controller
from digitalpinyin.engine import Engine


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def engine():
    return Engine()


class Backend:
    def __init__(self, handle, report):
        self.handle = handle
        self.report = report
        self.commits = []
        self.running = False

    def start(self):
        self.running = True

    def stop(self):
        self.running = False

    def commit(self, text):
        assert self.running
        self.commits.append(text)


@pytest.mark.parametrize("key", ["0", "enter", "space"])
def test_confirmation(engine, key):
    c = Composer(engine)
    for digit in "64486":
        assert c.press(digit) == ""
    assert c.press(key) == "你好"
    assert not c.state.active
    assert c.press("0") == " "
    for passthrough in (
        "enter",
        "space",
        "plus",
        "minus",
        "multiply",
        "divide",
        "backspace",
        "escape",
        "decimal",
    ):
        assert c.press(passthrough) is None


def test_navigation_and_punctuation(engine):
    c = Composer(engine)
    c.press("6")
    c.press("4")
    c.press("7")
    assert c.state.selected.pinyin == "mi"
    c.press("minus")
    assert c.state.selected.text == "你"
    c.press("multiply")
    assert c.state.page_start == c.state.index == 5
    c.press("divide")
    assert c.state.index == 0
    c.press("minus")
    assert c.state.selected == c.state.choices[-1]
    c.press("plus")
    assert c.state.index == 0
    c.press("decimal")
    assert c.state.digits == "6"
    c.press("backspace")
    assert not c.state.active
    c.press("7")
    c.press("7")
    assert c.press("0") == "。"
    c.press("2")
    c.press("escape")
    assert not c.state.active


def test_partial_and_unmatched_input(engine):
    c = Composer(engine)
    for k in "6448634664426":
        c.press(k)
    assert c.choose(next(i for i, v in enumerate(c.state.choices) if v.text == "你好")) == "你好"
    assert c.state.digits == "34664426"
    assert c.press("enter") == "中国"
    for _ in range(MAX_DIGITS + 3):
        c.press("3")
    assert c.press("enter") == "3" * MAX_DIGITS


def test_switch_and_stale_output(app, engine):
    controller = Controller(engine, Backend)
    assert not controller.handle("6")
    controller.set_enabled(True)
    first = controller._backend
    for key in "644860":
        assert controller.handle(key)
    controller.handle("cancel")
    app.processEvents()
    assert not first.commits
    for key in "640":
        assert controller.handle(key)
    controller.set_enabled(False)
    controller.set_enabled(True)
    second = controller._backend
    first.report("stale failure")
    app.processEvents()
    assert not first.running and not first.commits and not second.commits
    assert controller.enabled
    for key in "644860346644260":
        assert controller.handle(key)
    app.processEvents()
    assert second.commits == ["你好", "中国"]
    controller.focus_changed(True)
    assert not controller.handle("6")
    controller.focus_changed(False)
    assert controller.handle("6")
    assert controller.handle("active")
    second.report("interrupted")
    app.processEvents()
    assert not controller.enabled and not controller.handle("active")


def test_native_candidate_surface(app, engine):
    controller = Controller(engine, Backend)
    controller.set_enabled(True)
    visible = []
    overlay = []
    controller.preview.connect(overlay.append)
    controller._backend.present = lambda state: visible.append(state.active) or True
    for k in "64486":
        controller.handle(k)
    app.processEvents()
    controller.handle("enter")
    app.processEvents()
    assert visible == [True, False]
    assert not overlay
    controller.set_enabled(False)


def test_click_to_type_and_permission_failure(app, engine):
    class NoPermission(Backend):
        def start(self):
            raise PermissionError("请授权")

    controller = Controller(engine, NoPermission)
    window = Window(controller, engine, use_tray=False)
    window.show()
    app.processEvents()
    width = window.width()
    QTest.mouseClick(window.switch, Qt.LeftButton)
    app.processEvents()
    assert not window.switch.isChecked() and not controller.enabled
    assert window.problem.isVisible() and window.problem.text() == "请授权"
    assert window.width() == width
    for key in "64486":
        QTest.mouseClick(window.keys[key], Qt.LeftButton)
    assert window.practice.state.selected.text == "你好"
    QTest.mouseClick(window.display, Qt.LeftButton, pos=QPoint(40, 90))
    assert window.output == "你好"
    QTest.keyClicks(window, "34664426")
    QTest.keyClick(window, Qt.Key_Return)
    assert window.output == "你好中国"
    QTest.mouseClick(window.keys["decimal"], Qt.LeftButton)
    assert window.output == "你好中"
    window.clear()
    assert not window.output
    window.hide()


def test_window_toggle_does_not_duplicate_local_input(app, engine):
    control = Controller(engine, Backend)
    window = Window(control, engine, use_tray=False)
    window.show()
    app.processEvents()
    QTest.mouseClick(window.switch, Qt.LeftButton)
    assert window.switch.isChecked() and control.enabled
    control.focus_changed(True)
    assert not control.handle("6")
    QTest.keyClicks(window, "640")
    assert window.output == "你"
    assert not control._backend.commits
    QTest.mouseClick(window.switch, Qt.LeftButton)
    assert not window.switch.isChecked() and not control.enabled
    window.hide()


def test_desktop_positions_match_phone_letters(app, engine):
    window = Window(Controller(engine, Backend), engine, use_tray=False)
    window.adjustSize()
    rows = [
        [("7", "，。？！"), ("8", "ABC"), ("9", "DEF")],
        [("4", "GHI"), ("5", "JKL"), ("6", "MNO")],
        [("1", "PQRS"), ("2", "TUV"), ("3", "WXYZ")],
    ]
    for row in rows:
        buttons = [window.keys[key] for key, _ in row]
        assert [b.hint for b in buttons] == [letters for _, letters in row]
        assert buttons[0].x() < buttons[1].x() < buttons[2].x()
        assert len({b.y() for b in buttons}) == 1
    assert window.keys["7"].y() < window.keys["4"].y() < window.keys["1"].y()

    window.press("1")
    assert window.practice.state.digits == "1"
    assert window.keys["1"].hint == "PQRS"
    assert window.keys["7"].hint == "换拼音"
    for key in "463460":
        window.press(key)
    assert window.output == "拼音"
    assert window.keys["7"].hint == "，。？！"
    window.press("7")
    window.press("0")
    assert window.output == "拼音，"


def test_dismissed_overlay_forgets_previous_candidates(app, engine):
    from digitalpinyin.widgets import Overlay

    overlay = Overlay()
    composer = Composer(engine)
    for key in "64486":
        composer.press(key)
    overlay.present(composer.state)
    assert "你好" in overlay.accessibleDescription()
    composer.reset()
    overlay.present(composer.state)
    assert overlay.isHidden()
    assert not overlay.state.active
    assert not overlay.accessibleDescription()
