"""A small, synchronous state machine shared by practice and system-wide input."""

from dataclasses import dataclass

from .engine import Candidate, Engine
from .keymap import LETTERS, PUNCTUATION_KEY

PAGE = 5
MAX_DIGITS = 32
SYMBOLS = tuple(Candidate(ch, "标点", 0) for ch in "，。？！、：；…〜“”《》（）")


@dataclass(frozen=True)
class Composition:
    digits: str = ""
    choices: tuple[Candidate, ...] = ()
    index: int = 0

    @property
    def active(self):
        return bool(self.digits or self.choices)

    @property
    def selected(self):
        return self.choices[self.index] if self.choices else None

    @property
    def page_start(self):
        return self.index // PAGE * PAGE

    @property
    def visible(self):
        return self.choices[self.page_start : self.page_start + PAGE]

    @property
    def pages(self):
        return (len(self.choices) + PAGE - 1) // PAGE


class Composer:
    def __init__(self, engine: Engine):
        self.engine = engine
        self.state = Composition()

    def reset(self):
        self.state = Composition()

    def _lookup(self, digits):
        self.state = (
            Composition(digits, tuple(self.engine.lookup(digits, limit=90))) if digits else Composition()
        )

    def choose(self, index: int) -> str:
        candidate = self.state.choices[index]
        self._lookup(self.state.digits[candidate.consumed :])
        return candidate.text

    def press(self, key: str) -> str | None:
        """Return None to pass through, '' to consume, or the string to submit."""
        state = self.state
        if key == "cancel":
            self.reset()
            return None
        if key in LETTERS:
            if len(state.digits) < MAX_DIGITS:
                self._lookup(state.digits + key)
            return ""
        if key == PUNCTUATION_KEY:
            if not state.active:
                self.state = Composition(choices=SYMBOLS)
            elif state.digits and state.selected:
                # Jump between alternative readings without changing candidate order.
                for offset in range(1, len(state.choices)):
                    pos = (state.index + offset) % len(state.choices)
                    if state.choices[pos].pinyin != state.selected.pinyin:
                        self.state = Composition(state.digits, state.choices, pos)
                        break
            elif not state.digits:
                return self.press("plus")
            return ""
        if not state.active:
            return " " if key == "0" else None
        if key in ("enter", "0", "space"):
            if state.selected:
                return self.choose(state.index)
            self.reset()
            return state.digits
        if key == "escape":
            self.reset()
            return ""
        if key in ("decimal", "backspace"):
            self._lookup(state.digits[:-1])
            return ""
        if key in ("plus", "minus", "multiply", "divide"):
            if state.choices:
                direction = 1 if key in ("plus", "multiply") else -1
                if key in ("plus", "minus"):
                    index = (state.index + direction) % len(state.choices)
                else:
                    index = (state.index // PAGE + direction) % state.pages * PAGE
                self.state = Composition(state.digits, state.choices, index)
            return ""
        return None
