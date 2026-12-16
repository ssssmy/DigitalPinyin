"""Keep native callbacks synchronous and perform all GUI and text output work on Qt."""

from threading import RLock

from PySide6.QtCore import QObject, Qt, Signal, Slot

from . import platforms
from .composition import Composer, Composition


class Controller(QObject):
    preview = Signal(object)  # Composition for the overlay
    switched = Signal(bool, str)
    _updated = Signal(int, int, object, str)
    _failed = Signal(int, str)

    def __init__(self, engine, factory=platforms.create_backend):
        super().__init__()
        self._composer = Composer(engine)
        self._factory = factory
        self._backend = None
        self._lock = RLock()
        self._generation = 0
        self._context = 0
        self._in_window = False
        self._updated.connect(self._deliver, Qt.QueuedConnection)
        self._failed.connect(self._fail, Qt.QueuedConnection)

    @property
    def enabled(self):
        return self._backend is not None

    def set_enabled(self, enabled):
        if self.enabled == enabled:
            return
        if not enabled:
            self._stop()
            return
        self._generation += 1
        generation = self._generation
        try:
            self._backend = self._factory(
                self.handle, lambda message: self._failed.emit(generation, message)
            )
            self._backend.start()
        except (OSError, RuntimeError, ImportError) as error:
            self._stop(str(error))
        else:
            self.switched.emit(True, "")

    def _stop(self, message=""):
        with self._lock:
            self._generation += 1
            backend, self._backend = self._backend, None
            self._composer.reset()
        if backend is not None:
            backend.stop()
        self.preview.emit(Composition())
        self.switched.emit(False, message)

    def focus_changed(self, in_window):
        with self._lock:
            self._in_window = in_window
            self.handle("cancel")
        if in_window:
            self.preview.emit(Composition())

    def handle(self, key):
        with self._lock:
            if key == "active":
                return self._composer.state.active
            if key == "cancel":
                self._context += 1
                if self._composer.state.active:
                    self._composer.reset()
                    self._updated.emit(self._generation, self._context, self._composer.state, "")
                return False
            if not self.enabled or self._in_window:
                return False
            result = self._composer.press(key)
            if result is None:
                return False
            self._updated.emit(self._generation, self._context, self._composer.state, result)
            return True

    @Slot(int, int, object, str)
    def _deliver(self, generation, context, state, text):
        if generation != self._generation or not self.enabled or self._in_window:
            return
        try:
            if text and context == self._context:
                self._backend.commit(text)
            if state is self._composer.state:
                present = getattr(self._backend, "present", None)
                if not present or not present(state):
                    self.preview.emit(state)
        except (RuntimeError, OSError) as error:
            self._stop(str(error))

    @Slot(int, str)
    def _fail(self, generation, message):
        if generation == self._generation and self.enabled:
            self._stop(message)
