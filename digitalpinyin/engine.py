"""Offline nine-key pinyin lookup. No user input is persisted."""

import gzip
from bisect import bisect_left
from dataclasses import dataclass
from heapq import nlargest
from itertools import chain
from math import exp, log
from operator import itemgetter
from pathlib import Path

from .keymap import LETTERS

_LEXICON = Path(__file__).with_name("data") / "lexicon.tsv.gz"
_DIGITS = frozenset(LETTERS)
_CORPUS_SIZE = 60_000_000  # Approximate sum of frequencies in jieba's dict.txt.
_BEAM = 4


@dataclass(frozen=True, slots=True)
class Candidate:
    text: str
    pinyin: str
    consumed: int


def _decode(row: bytes, consumed: int):
    _, freq, word, spelling = row.split(b"\t")
    return int(freq), Candidate(word.decode(), spelling.decode(), consumed)


class Engine:
    """Search sorted UTF-8 records without building a Python object per entry."""

    def __init__(self):
        with gzip.open(_LEXICON, "rb") as source:
            self._rows = source.read().splitlines()

    def _matches(self, code: bytes, count: int, kind: bytes = b""):
        # Columns are key, frequency, text and pinyin. Each key is already
        # ordered by frequency, so common words need only a handful of reads.
        key = kind + code + b"\t"
        start = bisect_left(self._rows, key)
        for i in range(start, min(start + count, len(self._rows))):
            row = self._rows[i]
            if not row.startswith(key):
                break
            yield _decode(row, len(code))

    def _complete(self, code: bytes):
        if len(code) <= 3:
            yield from self._matches(code, 45, kind=b"+")
            return

        # Strict continuations start with another digit, not the tab delimiter.
        start = bisect_left(self._rows, code + b"0")
        stop = bisect_left(self._rows, code + b":")
        best = nlargest(12, self._rows[start:stop], key=lambda row: int(row.split(b"\t", 2)[1]))
        for row in best:
            yield _decode(row, len(code))

    def _phrases(self, code: bytes):
        # Keep the best few paths to each word boundary. Add log probabilities
        # so a known phrase usually beats a string of isolated characters.
        paths = [[] for _ in range(len(code) + 1)]
        paths[0] = [(0.0, "", "")]
        for end in range(1, len(code) + 1):
            options = []
            for start in range(end):
                if not paths[start]:
                    continue
                # The caller has already included exact, single-word matches.
                if start == 0 and end == len(code):
                    continue
                for freq, word in self._matches(code[start:end], _BEAM):
                    weight = log(freq / _CORPUS_SIZE)
                    for score, text, spelling in paths[start]:
                        options.append(
                            (score + weight, text + word.text, (spelling + " " + word.pinyin).lstrip())
                        )
            paths[end] = nlargest(_BEAM, options, key=itemgetter(0))
        for score, text, spelling in paths[-1]:
            yield exp(score) * _CORPUS_SIZE, Candidate(text, spelling, len(code))

    def lookup(self, digits: str, limit: int = 45) -> list[Candidate]:
        """Rank physical keypad digits. Shorter matches leave a suffix to convert."""
        if not digits or limit < 1 or not _DIGITS.issuperset(digits):
            return []
        code = digits.encode()
        exact = list(self._matches(code, limit))
        ranked = exact.copy()
        if len(code) >= 4:
            ranked.extend(self._phrases(code))

        # Prefer a common full spelling. Let frequent initial-letter shortcuts
        # and close completions outrank rare or ambiguous exact spellings.
        primary = nlargest(2, ranked, key=itemgetter(0))
        ranked.extend((freq * 0.26, item) for freq, item in self._matches(code, 24, kind=b"~"))
        for freq, item in self._complete(code):
            missing = len(item.pinyin.replace(" ", "")) - len(code)
            ranked.append((freq * 0.08 / missing, item))
        ranked.sort(key=itemgetter(0), reverse=True)

        # Expose shorter independent words even when the full code has many
        # homophones. Picking one leaves the rest of the buffer convertible.
        shorter = [
            (freq * end**2, item)
            for end in range(2, len(code))
            for freq, item in self._matches(code[:end], 8)
        ]
        shorter.sort(key=itemgetter(0), reverse=True)
        unique = {}
        if len(code) > 1:
            for (freq, item), minimum in zip(primary[:limit], (200, 20_000)):
                if freq >= minimum:
                    unique[item.text] = item
        # Keep room for less frequent homophones before more predictions.
        for _, item in chain(ranked[:5], shorter[:2], ranked[5:10], exact, ranked[10:], shorter[2:]):
            if len(unique) == limit:
                break
            unique.setdefault(item.text, item)
        return list(unique.values())
