# DigitalPinyin · 九键拼音

[![桌面构建与测试](https://github.com/ssssmy/DigitalPinyin/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/ssssmy/DigitalPinyin/actions/workflows/build.yml)
[![MIT](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)

<img align="right" src="docs/window.png" width="258" alt="九键拼音主窗口，右上角是全局开关，试打键盘按电脑小键盘的位置排列">

**用电脑右侧的实体数字小键盘，像在手机上一样打拼音。** 打开开关，在聊天框、浏览器或编辑器中按 `64486`，再按小键盘回车，就能输入「你好」。关闭开关，小键盘恢复数字输入。

支持 macOS、Windows 和 Linux。内置约 35 万条读音记录，全拼、简拼、前缀补全和连续组词都在本机完成。

[下载安装包](https://github.com/ssssmy/DigitalPinyin/releases/latest) · [开始使用](#开始使用) · [按键速查](#按键速查) · [从源码运行](#从源码运行) · [反馈问题](https://github.com/ssssmy/DigitalPinyin/issues)

## 为什么「你好」是 64486？

**字母跟着手机九键的位置走，数字看电脑的键帽。** 电脑小键盘的上排是 `7 8 9`，所以手机上排中间的 ABC 在电脑上对应 `8`。

| 左列 | 中列 | 右列 |
| :---: | :---: | :---: |
| **7** ，。？！ | **8** ABC | **9** DEF |
| **4** GHI | **5** JKL | **6** MNO |
| **1** PQRS | **2** TUV | **3** WXYZ |

每个字母按一次。拼 `ni hao` 时，`n i` 对应 `6 4`，`h a o` 对应 `4 8 6`。拼音里的 ü 用 v，按 `2`。

<br clear="right">

<img src="docs/candidates.png" width="580" alt="按下 64486，候选窗显示 ni hao，首选词是你好">

## 开始使用

1. **安装并打开 DigitalPinyin。** 从 [GitHub Releases](https://github.com/ssssmy/DigitalPinyin/releases/latest) 选择对应的系统和处理器架构，也可以[从源码运行](#从源码运行)。首次开启前请查看下方的平台要求。
2. **先试打。** 开关默认关闭。用鼠标点窗口里的按键，或在窗口内按数字键试打，不需要全局键盘权限。
3. **开启全局输入。** 打开右上角开关，切到其他应用的文本框，按实体小键盘上的 `64486`，用小键盘回车确认。也可以试试 `146346`（拼音）、`34664426`（中国）或 `368464`（我爱你）。
4. **切回数字。** 在主窗口或托盘菜单中关闭开关。其他应用中的主键盘数字行始终可以输入数字。

| 平台 | 全局输入需要什么 |
| --- | --- |
| macOS | Apple 芯片版请打开 `.dmg`，将应用拖进「应用程序」。首次开启时，在「系统设置 → 隐私与安全性 → 辅助功能」中允许应用，再打开开关。若仍无法启用，按提示检查「输入监控」并重启应用。 |
| Windows | x64 版运行 `Setup.exe` 安装，打开 Num Lock。管理员权限的窗口可能拒绝普通应用发送的文字。 |
| Linux · X11 | 打开 Num Lock，需要 XTEST 和支持 `Ctrl+V` 的文本框。部分终端及禁用粘贴的应用不支持。 |
| Linux · Wayland | 打开 Num Lock，需要已运行的 IBus、已选中的常规输入源和支持 IBus 的应用。系统的 `/usr/bin/python3` 需要能加载 IBus 绑定。在 Debian / Ubuntu 上安装 `ibus python3-gi gir1.2-ibus-1.0`。仅使用 Fcitx 的会话暂不支持。 |

Linux 安装包在 Ubuntu 24.04 上构建。使用 `.deb` 安装后，从应用菜单打开「九键拼音」。使用 `.tar.gz` 时，解压后运行 `./DigitalPinyin/DigitalPinyin`，请保留整个目录。

v0.0.1 的 macOS 包采用临时签名，未经过 Apple 公证，Windows 安装程序未签名。系统可能提示无法验证开发者。发布页提供 `SHA256SUMS.txt` 供核对下载文件。

有托盘或菜单栏图标时，开启全局输入后关闭窗口会让程序留在后台。没有托盘时请最小化窗口。退出程序会停止转换。

## 按键速查

| 按键 | 拼写时的操作 |
| --- | --- |
| `+` / `−` | 选下一个 / 上一个词 |
| `×` / `÷` | 翻到下一页 / 上一页，每页五个候选词 |
| `7` | 切换读音。没有拼写时按一次打开标点，再按切换标点 |
| 小键盘回车、`0` 或空格 | 确认选中词。没有候选词时提交原数字，空闲时按 `0` 输入空格 |
| 小键盘小数点或 Backspace | 删除一位数字 |
| Esc | 取消当前拼写 |

一次最多输入 32 位。选中只匹配前半段的词后，剩余数字会继续参与选词。全局候选用键盘操作，窗口内试打时也可以点击候选词。

## 隐私与兼容性

- 全局开关打开时，应用需要处理系统键盘事件。应用不保存按键历史，也不上传输入内容。部分网页或自绘密码框无法可靠识别，输入密码、验证码前请先关闭开关。
- X11 会暂时把候选词放到剪贴板，再尝试恢复原内容。剪贴板历史工具可能保留文字，特殊格式也可能无法完整恢复。
- Wayland 使用 IBus 原生候选窗。关闭时会尝试恢复原输入源，手动切换到其他输入源会停止九键模式。

## 从源码运行

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Git。项目默认使用 Python 3.12，仓库已包含生成好的词库。

在 Linux 上，当前锁定的 PySide6 依赖要求 x86_64 使用 glibc 2.34 或更高版本，ARM64 使用 glibc 2.39 或更高版本。可以用 `getconf GNU_LIBC_VERSION` 查看本机版本。

```sh
git clone https://github.com/ssssmy/DigitalPinyin.git
cd DigitalPinyin
uv sync --locked
uv run python -m digitalpinyin
```

Linux 桌面需要中文字体和 Qt 平台依赖。若提示缺少 xcb 插件或系统库，请参考[构建工作流](.github/workflows/build.yml)中的 Ubuntu 依赖列表。

### 测试与打包

```sh
uv run pytest -q
uv run python -m digitalpinyin --self-test
uv run python scripts/package.py
```

`--self-test` 检查平台模块、窗口和 `64486 → 你好` 的转换，不接管系统键盘。请在目标操作系统中运行打包命令。

| 平台 | 本地构建后如何启动 |
| --- | --- |
| macOS | 打开 `dist/DigitalPinyin.app`。构建脚本使用临时签名，不包含 Apple 公证。 |
| Windows | 双击 `dist\DigitalPinyin\DigitalPinyin.exe`，保留所在文件夹。 |
| Linux | 运行 `./dist/DigitalPinyin/DigitalPinyin`，保留所在目录。 |

[开发与集成测试](docs/development.md) · [报告兼容性问题](https://github.com/ssssmy/DigitalPinyin/issues/new)

## 许可与致谢

项目代码采用 [MIT 许可](LICENSE)。离线词库基于 jieba 和 pypinyin，详见[词库来源与许可](digitalpinyin/data/NOTICE.txt)。Qt、PySide6 等依赖保留各自的[第三方许可](licenses/README.txt)。
