---
name: pad-ui-design
description: 在设计、实现或评审 Arena Pad 界面时查阅 UI Design 业务稿与 UI KIT 规范，按节点树、标题和实际状态完成可信 HTML 的逐页适配与回放，并让 Figma、React、Vue 复用同一份来源映射。
---

# Pad 设计工作流

本文件的上三级为完整 Skill 根目录。先确认 [安装说明](../../../INSTALL.md) 和 [本地知识库](../../../knowledge/README.md)。所有命令从该根目录运行，用户的项目输入和输出用绝对路径指定。若只有本子目录，按完整仓库安装。首次 `python tools/setup_skill.py --prepare`，后续 `python tools/setup_skill.py`。

## 一次处理完整交互原型

收到可信 HTML 时，默认在同一次任务完成整份可到达界面的重建、验证和修复，最终交付一份离线单文件。用户明确指定局部、框架、评审或其他交付时按其要求执行。原型的业务数据、事件与状态转移由输入决定。设计样本仅提供布局、组件、外观和已定义的行为证据。

1. 先做静态和运行时扫描。核对 HTML、CSS、媒体查询、业务字段、嵌入资源、控件、路由、表单、图标和可见性。只在断网的临时浏览器上下文中运行可信副本。保存原文件。保存、导入、删除、结束任务等操作仅用可丢弃的局部测试状态，禁止触发现实系统变化。
2. 走完主导航、任务列表与各行操作、记录详情、内外页签、出车收车、录制、配置、消息、弹窗、菜单、返回等实际存在的入口。区分任务模式、权限、未配置、无数据、进行中、失败、禁用和弹层。逐次记录触发器、前置条件、结果和可到达路径。同名行也要分别验证。
3. 对每个状态单独提取原始 Title、字段、容器和组件关键词。按页面 → 模块 → 组件顺序检索。先读 [入口目录](../../../knowledge/directory.md)，再按具体 ID 读完整子树。核对父级、尺寸、顺序、母版、覆盖值、变量、字体、图标和状态。只对证据充分的同名候选作选择。禁止将任一示例 ID 设为全局页面模板。
4. 生成前保存状态清单、候选、差异和逐页映射。缺少同页原稿时用已定位的模块、组件与可追溯取值组装，报告对应范围。缺失母版保留实例的有效字段，未定义的交互或缺失的照片、车辆数据、地图与轨迹不补造。保留输入的实际内容和业务逻辑。
5. 成品运行同一组操作，核对业务指纹、脚本、控件、下载、路由、资源和输入值。检查标准竖屏、窄屏和横屏的全页截图，逐项看错位、遮挡、溢出、长文、弹窗、状态切换、滚动和返回。任何页面只有外壳被适配、场景未覆盖或回放失败时，补充检索、样式或案例，在新目录重新测试。不得修改输入来让检查通过。
6. 打开实际的 `design.html`，复查 `delivery.json` 和待审核项。能够修复的缺口先修复。确实无法验证的路径、资源缺失、字体替代、未审批变体和无可见变化的操作分别列明。测试截图、报告、缓存和用户原型留在本地。不要把中间预览当作整份结果，不得替代人工评审签字。

逐状态看 `layer-evidence.json` 的实际图层来源和 `mapping.json` 中的 `layerStyles`、`withheld`。某状态缺少图层证据时，核对原稿的标题、父级和已有变体，再补充 `bindings` 或 `layerBindings`。不能把通用角色参考当成已找到同页设计。在 `coverage.unvisited` 找到可编辑字段时补充真实的本地填写案例，重新扫描。

```sh
python tools/one_shot.py "/path/to/input.html" "/path/to/new-private-output"
python tools/one_shot.py "/path/to/input.html" "/path/to/another-output" --cases "/path/to/journeys.json"
```

见 [走查流程](../../../core/prototype.md)。只允许可信、自包含输入。若结构陌生或案例需要先输入字段，不等用户逐页提醒。阅读原型和失败证据，在本次任务补足对应的路径与实现，再执行完整复测。

## 入口和权威顺序

1. [48 个一级入口及有序树摘要](../../../standards/figma-link-input.json) 确定边界。先按[分类目录](../../../standards/figma-link-catalog.md)找到[组件终极形态](../../../pad/组件终极形态/README.md)中的对应页面，再查[源组件库](../../../pad/源组件库/README.md)具体变体与实例位置。[原稿目录](../../../knowledge/directory.md)保留全部画板和组件定位。
2. [UI Design](https://www.figma.com/design/lUJkb9uPihWaURQ6WTC9mk/arena_pad?node-id=59711-115883) 对应 `drafts`，包含 37 个入口、84,456 个子节点、20 个组件集、111 个组件。排除名为 Section 3 的 `142724:47123` 及所有下级。原文件其他页面不属于本命名空间。
3. [UI KIT](https://www.figma.com/design/lUJkb9uPihWaURQ6WTC9mk/arena_pad?node-id=144411-31425) 对应 `components`，包含 11 个入口、3,608 个子节点、17 个组件集、194 个组件。两个命名空间来自同一文件。以文件、命名空间、页面、节点 ID 和记录摘要定位。
4. [应用标准](../../../pad/设计标准.md)、[九组标准字段](../../../standards/README.md) 和 [取值索引](../../../standards/application-token-index.json) 解释具体语义。[覆盖报告](../../../knowledge/coverage.json) 说明特殊记录、范围外引用和素材边界。

证据冲突时依次使用**精确源节点、实例覆盖与母版绑定 → 当前对应页面 → 已审核标准 → 说明文档 → 统计观察**。产品和 UI KIT 的主色不同。调用任务原稿时以具体应用场景为准。不得按多数色、相似名称、时间猜测或历史截图统一差异。

## 选取与检验

```sh
python tools/knowledge.py find --ns drafts --title 配置 --kind SECTION
python tools/knowledge.py find --ns drafts --parent 59971:25404 --visible --kind FRAME
python tools/knowledge.py show drafts 59971:25405 --tree --with-masters
python tools/knowledge.py where-used drafts 59971:16824
python tools/knowledge.py show components 144411:33053 --tree
python tools/query_standard.py drafts 60120:96078 --group layout
python tools/query_standard.py drafts 60144:17810 --group vector --paths
```

- 逐个检查 `childIDs`、`masterReferences`、`sourceLinks`、`missingMasters`、`variantValues`、`styleEvidence`、`interactions` 与 `subtreeAssets`。`effective` 为显示字段。原生字段保留结构、覆盖值和几何引用。实例展开的 ID 含分号时在命令行加引号。
- 每个映射保留来源、目标和页面 ID、父级、`recordSha256`、状态、变体、布局、允许替换的业务插槽及缺失项。隐藏层和待审条目只作参考。未知母版和未解析的变量不能按同名推测。
- 九组字段分别为身份、几何、布局、绘制、排版、绑定、组件、交互与矢量。逐项核对字号及行高单位、文字分段、效果、描边、间距、旋转与镜像、约束、遮罩、裁切、嵌套顺序、完整路径及导出参数。

## 多端与验收

按[跨端复用协议](../../../core/design-protocol.md)先生成同一份 Design Plan，再为 Figma、React、Vue 和 HTML 编译。严格模式要求确切源记录、真实审核证据、变体状态、布局和可替换的插槽。Figma 复用原始可编辑实例并保留约束、层级与变量绑定。React 和 Vue 使用同一份组件模型与样式，只在框架层适配事件和状态。每个接入目标都要核验对应实现。缺少审核或映射时停止严格输出，清楚区分待审 HTML 样板。

逐项检查结构、几何、视觉、状态、交互、多端一致性与证据。用同视口、同字体的参考图和目标截图测量差异。浏览器合成示例通过只能证明被测试的流程和适配器行为。发布前必须依照 [验收清单](../../../validation/acceptance.md) 复核真实原稿和交互证据。

资源更新仍需比对两个页面的树摘要、素材与所有索引。用户文件和本地审核材料不得随 Skill 发布。
