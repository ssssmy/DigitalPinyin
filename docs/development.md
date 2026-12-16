# 开发与测试

先按 [README](../README.md#从源码运行) 安装依赖。普通单元测试只处理模拟按键，不会启用全局输入。

```sh
uv run ruff check digitalpinyin scripts tests
uv run pytest -q
uv run python -m digitalpinyin --self-test
```

## 修改词库与键位

[键位表](../digitalpinyin/keymap.py) 同时用于生成词库、解析按键和绘制键盘。调整字母分组或词频后，运行下面的命令重建索引，连同代码一起提交新词库。

```sh
uv run scripts/build_lexicon.py
uv run pytest -q tests/test_engine.py tests/test_application.py
```

生成脚本单独声明了 jieba、pypinyin 的版本，应用运行时无需安装这两个库。字词来源和许可证在 [NOTICE.txt](../digitalpinyin/data/NOTICE.txt)。

## Linux 输入集成测试

以下测试会模拟按键或更改输入源，只在隔离的虚拟桌面中运行。

### X11

安装 Xvfb 和 xauth 后，在独立的 X11 会话中运行。测试包括实体键码映射、候选窗焦点、上屏、剪贴板恢复和关闭开关后的数字输入。

```sh
xvfb-run -a env DIGITALPINYIN_TEST_X11=1 QT_QPA_PLATFORM=xcb uv run pytest -q tests/test_linux.py
```

### IBus

在单独的 D-Bus 会话中启动 IBus 守护进程，初始输入引擎设为 `xkb:us::eng`，确保还可切换到 `xkb:gb::eng`。测试用的 Python 需要能导入 gi 和 pytest。

```sh
DIGITALPINYIN_TEST_IBUS=1 python -m pytest -q tests/test_ibus.py
```

此用例验证 IBus 接口。Wayland 桌面上的候选窗显示和按键处理还需在目标应用中检查。

## 桌面包

`uv run python scripts/package.py` 使用 PyInstaller 为当前操作系统打包。项目也提供 [Windows x64 便携包脚本](../scripts/windows_portable.py)，可在其他系统上用 Zig 0.14.1 交叉构建。设置环境变量 `ZIG` 可指定编译器路径。

```sh
uv run python scripts/windows_portable.py
```

## 实体键盘验收

1. 关闭全局开关，在其他应用的空白文本框中用小键盘输入 `64486`，确认收到原数字。
2. 清空文本框，打开开关，重新输入 `64486`。首选应为「你好」，确认前文本框保持为空。
3. 按小键盘回车确认，再按 `7` 和 `0`，应得到「你好，」。按主键盘数字行的 `8`，应追加数字。
4. 输入 `64`，按 Esc 取消，再切换应用，确保候选窗消失，没有残留文字。
5. 关闭开关并确认小键盘已恢复数字输入。

反馈问题时请写明操作系统、桌面环境、输入法框架、目标应用和复现按键。请使用示例文字，避免附上真实的敏感输入。

### 从版本标签生成安装包

先在 GitHub Actions 的 **Desktop builds** 工作流中运行 **Run workflow**，分支选 `main`，`release_tag` 填写已有标签，如 `v0.0.1`。工作流从该标签检出应用源码，从所选分支读取安装包脚本。版本号须与标签对应。每个平台都会运行测试并验证安装包，构建产物保留七天。

需要发布时，在 **Upload verified installers** 中填写同一个标签和上一步运行页面网址末尾的数字 ID。此操作会向该标签已有的 GitHub Release 上传六个桌面包和 `SHA256SUMS.txt`。上传前会核对构建结果、源码提交和文件校验值。已有的同名文件只有在校验值相同时才会跳过，内容不同时会停止发布。
