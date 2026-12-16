import pytest

from digitalpinyin.engine import Candidate, Engine
from digitalpinyin.keymap import LETTERS, PUNCTUATION_KEY


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.mark.parametrize(
    "digits, text, spelling",
    [
        ("64", "你", "ni"),
        ("486", "好", "hao"),
        ("64486", "你好", "ni hao"),
        ("34664426", "中国", "zhong guo"),
        ("368464", "我爱你", "wo ai ni"),
        ("349349", "谢谢", "xie xie"),
        ("146346", "拼音", "pin yin"),
        ("1421298", "输入法", "shu ru fa"),
        ("3464864", "银行", "yin hang"),
        ("846641464", "重庆", "chong qing"),
        ("62", "女", "nv"),
    ],
)
def test_first_choice(engine, digits, text, spelling):
    assert engine.lookup(digits, limit=1) == [Candidate(text, spelling, len(digits))]


def test_compose_and_select_in_stages(engine):
    digits = "6448634664426"
    choices = engine.lookup(digits)
    assert choices[0] == Candidate("你好中国", "ni hao zhong guo", len(digits))
    first = next(item for item in choices if item.text == "你好")
    assert first.consumed == 5
    assert engine.lookup(digits[first.consumed :])[0].text == "中国"


def test_physical_key_positions():
    assert PUNCTUATION_KEY == "7"
    assert [LETTERS[key] for key in "89456123"] == [
        "ABC",
        "DEF",
        "GHI",
        "JKL",
        "MNO",
        "PQRS",
        "TUV",
        "WXYZ",
    ]


def test_initials_and_completion(engine):
    assert Candidate("你好", "ni hao", 2) in engine.lookup("64", limit=5)
    assert Candidate("中国", "zhong guo", 2) in engine.lookup("34", limit=5)
    assert engine.lookup("6448")[0] == Candidate("你好", "ni hao", 4)
    # The first missing letter s in shi is on physical key 1.
    assert Candidate("你好世界", "ni hao shi jie", 5) in engine.lookup("64486")
    for key in LETTERS:
        assert engine.lookup(key)[0].consumed == 1


def test_ambiguous_keys_and_polyphonic_characters(engine):
    assert Candidate("高", "gao", 3) in engine.lookup("486", limit=5)
    assert Candidate("行", "xing", 4) in engine.lookup("3464", limit=5)
    assert Candidate("行", "hang", 4) in engine.lookup("4864", limit=5)
    assert Candidate("重", "chong", 5) in engine.lookup("84664", limit=5)
    assert engine.lookup("24")[0] == Candidate("提", "ti", 2)
    assert "是" not in {choice.text for choice in engine.lookup("2", limit=5)}


def test_full_spellings_stay_accessible_among_predictions(engine):
    assert engine.lookup("64", limit=2) == [Candidate("你", "ni", 2), Candidate("米", "mi", 2)]
    assert Candidate("昊", "hao", 3) in engine.lookup("486", limit=90)


@pytest.mark.parametrize("digits", ["", "01", "7", "647486", "6 4", "nihao", "６４", "333333333"])
def test_empty_or_invalid_buffer(engine, digits):
    assert engine.lookup(digits) == []


def test_stable_limits_and_no_duplicate_text(engine):
    for digits in ["64", "486", "64486", "34664426", "34664428", "8" * 32]:
        choices = engine.lookup(digits, limit=90)
        assert len(choices) == len({item.text for item in choices}) <= 90
        assert all(0 < item.consumed <= len(digits) for item in choices)
        for n in [0, 1, 2, 5, 10, 45]:
            assert engine.lookup(digits, limit=n) == choices[:n]
