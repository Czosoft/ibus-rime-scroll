# 卷轴拼音 · ibus-rime-scroll

卷轴拼音是基于 librime 的 Linux IBus 前端。默认横排显示 6 个候选词，按 ↑ 或 ↓ 展开为 6 列 × 4 行。拼音显示在候选框里，确认后才将文字送入应用。

当前为实验版本，开发环境为 AnduinOS 2.0.2、GNOME 50 和 Wayland。微信和 Codex 曾出现重复上屏，修订后仍需在这两个应用中验证。

## 选词

输入 `shi`，按 ↓ 展开，再按 → 和 ↓ 移到第二行第二列。`【】` 标记当前选中的词。

单行时，光标紧靠末尾的字母，移到拼音中间时显示在两个字母之间。输入 `niohao` 后按三次 ←，光标移到 `nio|hao`。按 Backspace 得到 `ni|hao`，按空格即可输入“你好”。也可以直接在光标处补字母。展开卷轴后按 Esc 可回到刚才的编辑位置。

| 按键 | 操作 |
| --- | --- |
| ↑ / ↓ | 展开后上下移动，到达边缘时逐行滚动 |
| ← / → | 单行时逐字母移动拼音光标，展开时在当前行选词 |
| 空格 | 确认当前候选词 |
| 回车 / 小键盘回车 | 单行和展开时均直接输入原始拼音，与单按 Shift 相同。没有拼音时由应用处理 |
| 1–6 | 选择当前行对应的词 |
| Esc | 从四行收回单行 |
| Backspace / Delete | 分别删除光标左边或右边的字母。Delete 在末尾会删除最后一个字母，拼音为空时由应用处理 |
| 单按左或右 Shift | 没有待输入的拼音时，在中文和英文之间切换，短暂显示当前模式。有拼音时直接输入原文（例如 `nihao`），保持中文模式 |
| Caps Lock | 开启时直接输入英文和半角标点，未确认的拼音按原文上屏。关闭后恢复之前的语言和标点设置 |
| 单按 F13 | 中文模式下切换中文标点（`，。！？`）和英文标点（`,.!?`），短暂显示标点模式。保留正在输入的拼音、光标和卷轴选中位置。英文模式下由应用处理 |
| Page Up / Page Down | 翻页 |

如果按 F13 打开了系统设置，请检查桌面的快捷键和键盘布局。部分布局把实体 F13 映射为 `XF86Tools`，桌面可能会先拦截它。将该键映射为标准 `F13` 后再试。安装脚本不会修改键盘布局。

## 构建与测试

需要 C 编译器、Make、pkg-config、IBus 和 librime 开发文件。安装脚本与测试使用 Python 3、PyGObject、IBus 的 GObject Introspection 绑定。测试还需要 `dbus-run-session`。

请先用 ibus-rime 部署雾凇拼音。程序读取 `/usr/share/rime-data` 和 `~/.config/ibus/rime/build/` 下的编译结果，包括 `rime_ice.schema.yaml`。仓库不包含词库。

```sh
make
make test
```

测试在独立的 D-Bus 会话中运行，使用临时用户词库。有 X11 或 XWayland 和 GTK 3 时，可执行 `SCROLL_GTK_TEST=1 make test` 加测离屏输入框。

## 在 GNOME 桌面安装

在当前用户的图形会话中运行，安装时会重启 IBus 并切换输入源。先完成正在输入的文字。

```sh
/usr/bin/python3 install.py
```

若四行被拼成一条长横排，请检查 Customize IBus 扩展，关闭强制候选方向设置，让输入法控制排列方向。

卸载时执行以下命令。个人词库保留在 `~/.local/share/scroll-pinyin/data/`。

```sh
/usr/bin/python3 install.py --remove
```
