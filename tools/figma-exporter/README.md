# 从 Figma 按入口分批读取

平时使用 Skill 只需下载完整仓库。[离线浏览器](../../knowledge/index.html)已经包含两个指定页面的公开图层。需要检查来源变化、补充本地图片或分批核验图层时再使用本插件。它没有网络权限，不修改设计稿，不遍历其他页面和外部母版。导出文件含原始数据，仅供有权限的持有人在本地使用。

## 桌面端准备

1. 在 Skill 根目录执行 `python tools/setup_skill.py --prepare --index-only`。
2. 在 Figma 桌面端的开发插件菜单新建一个带 UI 的本地插件。读取 Figma 为它分配的 `manifest.json` 中的数字 ID。用实际 ID 替换下方的占位文字。一次准备两个插件时再追加 `--native-id 另一个插件ID`。每次生成选择新的输出目录。
3. 在 Figma 桌面端用「Plugins → Development → Import plugin from manifest」导入生成的 `.private/plugins/export/manifest.json`。若 Figma 已注册相同 ID，可在原开发插件目录中保留备份后使用生成的三个文件。
4. 打开[指定文件](https://www.figma.com/design/lUJkb9uPihWaURQ6WTC9mk/arena_pad?node-id=59711-115883)。运行「Pad · 只读分批导出」，输入原稿链接并选择范围。若文件键、页面或一级入口已变，先重新核对范围。

```sh
python tools/prepare_plugins.py --export-id Figma分配的数字ID
```

## 路径一 · 只恢复本地图片

不需要下载完整 `.fig`。选择「仅 14 张私有图片」，读取完成后点击「保存到本地」。把私有文件保存在 `.private/`，以下用 `media.local.json` 指代该文件。

```sh
python tools/restore_private.py --media .private/media.local.json --out .private/local-view
```

持有同一版原稿或全部有序分卷时，也可以直接使用 `python tools/restore_private.py --source "/path/to/source.fig.001" --out .private/local-view`。单文件用实际的 `.fig` 路径。两种方法任选一种。

打开 `.private/local-view/index.html`。本地版沿用原库的 84 张公开图片，按哈希核验 14 张仅供本地查看的图片。另一条引用与排除的新版截图重复，仅保留索引。页面可见的脱敏文案仍然保留。本地图片与截图可能包含真实环境和个人信息，请勿提交、分享或复制到公开目录。

## 路径二 · 核验分区和导出顺序

选择「全部分区」，也可以分别导出 UI Design、UI KIT，或每次只选一个一级入口。一次最多传输 180 条图层。单个大分区也会自动切批。每次保存一个 `.jsonl`，汇总时每个入口只能出现一次。

```sh
python tools/split_export.py .private/ui-design.jsonl .private/ui-kit.jsonl --out .private/live
python tools/compare_export.py .private/live
```

- `split_export.py` 验证文件键、版本、入口、连续偏移、父子结构、图层类型、原稿顺序和结束标记。确认完整后才写入目标目录。检查单一入口时可用 `--partial`，结果会列出缺失入口。后续完整核对请传入全部文件并更换输出目录。
- `compare_export.py` 逐条比较发布范围内的图层属性、文本脱敏后的公开值、矢量路径和布尔轮廓。返回值为零表示这些字段与当前库一致。工具无法核对已经删去的隐私字段内容。
- 工具仅接受已核对版本。新增页面、结构变动或素材变更都需要重新核实。不要为消除报错而修改源摘要。原生文件与在线图层的组合方式见[来源复核](../../core/full-decode-status.md)。

离线回归命令 `node tests/export-roundtrip.mjs .private/roundtrip-01` 从公开库构建模拟的 Plugin API 节点，调用实际导出代码并校验分批导入。该测试不连接 Figma。
