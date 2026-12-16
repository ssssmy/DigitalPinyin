# /// script
# requires-python = ">=3.11"
# dependencies = ["jieba==0.42.1", "pypinyin==0.55.0"]
# ///
"""Regenerate the bundled lexicon with `uv run scripts/build_lexicon.py`."""

import gzip
import sys
from collections import Counter
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory

from pypinyin import Style, pinyin

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from digitalpinyin.keymap import LETTERS

DEST = Path(__file__).resolve().parents[1] / "digitalpinyin" / "data" / "lexicon.tsv.gz"
KEYPAD = str.maketrans({letter.lower(): key for key, group in LETTERS.items() for letter in group})

# jieba's segmentation corpus underrepresents informal messages and recent tech terms.
# These floors also give common chat phrases useful initial-letter shortcuts.
COMMON = {
    200_000: "你好 谢谢 好的 我爱你",
    140_000: "吗",
    110_000: "好 啊 爱 再见 我们 哈哈 在吗 今天 没有 什么 怎么 可以",
    55_000: (
        "好吗 你好呀 你们 大家好 中午好 晚安 早上好 早安 晚上好 你好啊 你好吗 谢谢你 不客气 对不起 没关系 "
        "辛苦了 没事 没问题 收到 好吧 好了 好呀 好啊 可以吗 真的 是的 不知道 为什么 "
        "明天 现在 朋友 吃饭 开心 喜欢 爱你 想你 我想你 太好了 非常好 很好 很高兴 生日快乐 新年快乐"
    ),
    25_000: (
        "什么意思 我喜欢 我爱 今天晚上 明天见 天气 不错 吃了吗 吃饭了吗 上班 下班 回家 到了 马上 等一下 "
        "稍等 拜拜 加油 哈哈哈 没错 知道了 再说 请问 麻烦了 我知道了 我也是 我喜欢你 我想 "
        "手机 微信 支付宝 软件 电脑 系统 网络 互联网 视频 游戏 聊天 测试 开发 工作 学习 "
        "中文 汉字 汉语 拼音 输入 键盘 数字 输入法 语言 你好世界 中国人 北京 上海"
    ),
    5_000: (
        "拼 音 汉 语 键 盘 输 法 试 测 绿 呢 早上 中午 晚上 上午 下午 晚点 明天早上 不用谢 节日快乐 周末快乐 天气预报 "
        "吃什么 吃过了 一会儿 在哪里 怎么样 没什么 有时间 有空吗 一起 我可以 能不能 "
        "客服 地址 帮忙 发送 说话 支付 转账 搜索 安卓 苹果 华为 小米 朋友圈 小红书 抖音 "
        "淘宝 京东 快递 外卖 二维码 公众号 小程序 "
        "账号 密码 登录 注册 文件 下载 上传 图片 截图 编程 代码 人工智能 机器学习 大模型 "
        "九键 小键盘 数字键盘 数字小键盘 数字拼音 拼音输入法 九键输入法 词库 词语 候选词 "
        "跨平台 开关 开启 关闭 设置 切换"
    ),
}


def entries():
    source = distribution("jieba").locate_file("jieba/dict.txt")
    frequencies = {}
    for row in source.read_text(encoding="utf-8").splitlines():
        word, count, _ = row.split()
        if all("\u4e00" <= ch <= "\u9fff" for ch in word):
            # The corpus contains frequent isolated mojibake such as 紝 and 笉.
            # Keep extended characters searchable without boosting them above
            # the common simplified repertoire on ambiguous keypad codes.
            if len(word) == 1 and not word.encode("gb2312", errors="ignore"):
                frequencies[word] = 1
            else:
                frequencies[word] = int(count)
    for floor, words in COMMON.items():
        for word in words.split():
            frequencies[word] = max(floor, frequencies.get(word, 0))

    contextual = Counter()
    alternatives = []
    for word, count in frequencies.items():
        readings = pinyin(word, style=Style.NORMAL, heteronym=len(word) == 1)
        if len(readings) != len(word):
            continue
        main = " ".join(group[0] for group in readings)
        if main.isascii() and main.replace(" ", "").isalpha():
            yield count, word, main
        if len(word) > 1:
            for char, group in zip(word, readings):
                contextual[char, group[0]] += count
        else:
            for alternate in readings[0][1:]:
                if alternate.isascii() and alternate.isalpha():
                    alternatives.append((word, alternate, count))

    # A frequent character can have a very rare secondary reading (e.g. 是 ti).
    # Estimate the alternate's weight from phrases using that pronunciation,
    # with a small exception for particles usually written on their own.
    particles = {("地", "de"), ("谁", "shei"), ("得", "dei"), ("着", "zhao")}
    for word, alternate, count in alternatives:
        weight = min(count // 2, contextual[word, alternate] // 6)
        if (word, alternate) in particles:
            weight = max(weight, count // 20)
        yield max(1, weight), word, alternate


def build():
    counts = Counter()
    rows = []
    # Store exact spellings plus bounded short-prefix and initial-letter lists.
    # Longer prefixes are selective enough to look up directly in the sorted file.
    for freq, word, spelling in sorted(entries(), key=lambda entry: (-entry[0], entry[1])):
        digits = spelling.replace(" ", "").translate(KEYPAD)
        keys = [digits]
        for i in range(1, min(4, len(digits))):
            prefix = "+" + digits[:i]
            if counts[prefix] < 45:
                keys.append(prefix)
        if len(word) > 1 and freq >= 10:
            initials = "~" + "".join(part[0] for part in spelling.split()).translate(KEYPAD)
            if counts[initials] < 24:
                keys.append(initials)
        for key in keys:
            counts[key] += 1
            rows.append((key, f"{freq}\t{word}\t{spelling}\n"))

    DEST.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a fully closed gzip file. Keep it on the same filesystem so
    # replacement is atomic and a running app never sees a partial dictionary.
    with TemporaryDirectory(dir=DEST.parent) as staging:
        temporary = Path(staging) / DEST.name
        with gzip.GzipFile(temporary, mode="wb", mtime=0, compresslevel=9) as stream:
            for key, payload in sorted(rows, key=lambda row: row[0]):
                stream.write(f"{key}\t{payload}".encode())
        temporary.replace(DEST)
    print(f"{sum(n for k, n in counts.items() if k.isdigit()):,} readings, {len(rows):,} rows in {DEST}")


if __name__ == "__main__":
    build()
