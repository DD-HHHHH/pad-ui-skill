---
name: pad-ui-design
description: 用 Arena Pad 的 UI Design 与 UI KIT 离线原稿设计、还原和评审平板界面。按标题、父级和实例状态逐页匹配可信 HTML 原型，保留数据与交互，生成单文件并在断网浏览器复测。适用于工作台、出车收车、任务录制、标签数据、配置、设置、消息中心、弹窗，以及 Figma、React、Vue 组件复用。
---

# Pad UI 设计

本入口需要完整仓库。以当前文件所在目录为 Skill 根目录，先读 [项目 Skill](.agents/skills/pad-ui-design/SKILL.md)。在这个目录运行工具，不从调用方同名路径加载库或规则。

- [首次准备](INSTALL.md)执行 `python tools/setup_skill.py --prepare`。以后运行 `python tools/setup_skill.py`。只查原稿可用 `--prepare --index-only`。
- [知识库](knowledge/README.md)只收录指定 UI Design 和 UI KIT。Section 3 整个分区已排除。按源节点、父链、变体和实例覆盖取证，保留同名与缺失项。
- 收到可信自包含原型时，按[整份交互走查](core/prototype.md)执行 `python tools/one_shot.py "原型绝对路径" "新的私有输出目录"`。先识别页面和交互，再匹配原稿，最后生成与复测。需要前置数据或键盘操作时补充 `--cases` 并重跑。
- 检查各状态截图、未完成项、回放结果和输入输出摘要。实际打开最终 HTML，修复遗漏与错配后交付一份单文件。保留用户数据、原脚本与交互，不得把模板样例数据写入业务结果。未审核的设计映射必须明确说明。
