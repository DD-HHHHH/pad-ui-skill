# 安装 Pad UI Skill

将下面的内容交给 Codex 即可按仓库根目录安装。

```text
请安装完整的 Pad UI 设计 Skill，供我的 Codex 跨项目使用。
仓库 https://github.com/DD-HHHHH/pad-ui-skill
使用系统 skill-installer 的 install-skill-from-github.py，参数为
--repo DD-HHHHH/pad-ui-skill --ref main --path . --name pad-ui-design --method download
保留 SKILL.md、.agents、agents、knowledge、pad、standards、core、packages、tools 和其余工程文件。
在安装后的 pad-ui-design 根目录执行 python tools/setup_skill.py --prepare。
验证能查到任务画板 59971:25405、UI KIT 按钮 144411:33053 以及两个同名的「配置」分区。
若有同名安装，保留已有修改并说明差异。
```

## 手动检出与环境

```sh
git clone --depth 1 https://github.com/DD-HHHHH/pad-ui-skill.git
cd pad-ui-skill
python tools/setup_skill.py --prepare
python tools/setup_skill.py
```

- Python 3.10+，Node.js 22+ 和 npm。Windows 确认 Python 按 UTF-8 运行，macOS/Linux 可使用 `python3`。首次安装依赖和 Chromium 需要联网。已有浏览器可把环境变量 `PAD_BROWSER` 设为 Chromium 或 Chrome 可执行文件的绝对路径。
- 脚本只在 Skill 根目录工作，缺少 `node_modules` 时按锁文件执行 `npm ci --ignore-scripts --include=dev`。已有依赖保持不变。首次构建在 `.private/` 生成约 280 MiB 的 SQLite 索引，后续按版本摘要校验。预留约 1 GiB 以上可用空间，另给浏览器与项目证据留空间。
- 不需要 Figma 账号、原始分卷、访问令牌或外部 CDN。只想看图层可直接打开 `knowledge/index.html`。只想用查询工具可执行 `python tools/setup_skill.py --prepare --index-only`，无需 Node.js 和浏览器。
- Skill 列表尚未刷新时重新开启 Codex 对话。手动检出用于开发或工作区调用。全局安装时按上面的安装参数使用仓库根目录，单独复制 `.agents` 子目录会缺少资源。

## 使用示例

```text
请用 $pad-ui-design 读取我附的可信 HTML，在原业务数据和交互不变的前提下，按 Pad 原稿重建所有可到达页面和弹窗，检查竖屏、窄屏及横屏，交付一份 HTML，并说明仍待确认的映射。
```

运行随库示例时，输出目录须为空或尚未创建。每次复测换一个新目录以保留原证据。

```sh
python tools/one_shot.py examples/pad-prototype.html .private/demo-01 --cases examples/journeys.json
```

打开 `.private/demo-01/design.html`。检查 `delivery.json` 是否记录 `browserChecks: true`，再核对每份截图和待审内容。该命令会执行 HTML 自带的脚本，只对可信的本地原型使用。所有项目资料都应留在私有输出目录。
