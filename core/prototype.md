# 从可信交互原型到一份 Pad HTML

先在完整 Skill 根目录运行 `python tools/setup_skill.py --prepare`。目标是交付用户现有业务的一份可交互单文件。原型必须来自可信来源、UTF-8 编码、自包含。工具会执行原型脚本。浏览器使用临时上下文和离线响应，不能将其当作运行不可信代码的沙箱。

```sh
python tools/one_shot.py examples/pad-prototype.html .private/example-01 --cases examples/journeys.json
python tools/one_shot.py examples/operations.html .private/example-02
python tests/check_examples.py .private/example-01 .private/example-02
```

## 执行顺序

1. `tools/prototype.mjs` 读取输入摘要、脚本数量、样式、断点、DOM、尺寸、路由、文本、表单、菜单、图片和可交互控件。每条路径从新的断网上下文开始，只提供这份 HTML 和文件内嵌资源。下载事件只记录文件名并取消，浏览器原生对话框走取消分支，外部资源和新窗口会被记录并阻止交付。测试时的固定日期与随机序列仅用于复现。
2. 根据可见控件遍历状态图。相同标签的不同记录按唯一选择器和前置状态区分。检测页签、表单、下拉选项、按钮、模态层和路由返回。默认每次最多探索 40 个状态、180 条自动路径、7 层操作，动作后等待 80 ms。达到限制会留下失败证据。按实际业务添加输入案例、等待条件或提高合理的限制。未填写的可编辑字段、未处理的外部跳转和文件输入会阻止交付。无明显变化的操作另列在 `coverage.unchanged` 中。
3. `tools/source_plan.py` 使用当前状态的标题、父级、尺寸、业务字段和上下文检索可见应用稿。精确 ID 仍要验证范围。对证据充分的选择读取完整子树，列出实例、母版、素材、变体和交互。并列候选保留待审。`screen` 表示页面参考，`module` 是局部样本，`component-only` 仅引用实际组件。对话框不借用背景整页的标题。
4. `tools/compose_sample.py` 在生成前保存逐页设计计划、选择器、应用取值和原始来源。`core/prototype.css` 的角色选择器会绑定到实际可见过的 DOM。保留用户自己的资源和脚本，仅插入一段局部样式。可识别的无图标导航和录制组件会复用库内路径与装饰性车图。不存在的业务值不会被补成示例值。对无法映射的角色、仅有页面外壳的状态和近似实现单独记录。若全页只命中外壳，停止生成并扩展映射。
5. 回放所有原始前置路径，逐步比对路由、可见文字、输入值、选项、可用状态、下载、窗口和对话框。默认以 768 × 1150 做主走查，再对每个状态以 600 × 960 和 1150 × 768 分别重走输入与成品。检查脚本错误、缺图、横向溢出、新增重叠和截断。模态层和被遮挡的背景允许叠放，背景的业务内容仍须一致。
6. `tools/one_shot.py` 核验原输入、输出、库版本和所有截图的 SHA-256。移除新增样式后逐字核验原输入，只容许 UTF-8 文件头规范化。检查失败时读证据，先补足原型专属适配和走查，再在新目录运行。没有成功的 `delivery.json` 不可以提交该样板。即使自动测试成功，仍需实际打开 HTML，检查所有页面类型、切换行为、长文本、遮罩、反向导航、空数据、禁用态与截图。最终只提供成品，私有证据留在本地。

## 从页面落实到具体图层

`tools/layer_bindings.py` 在命中的可见子树内查找直接页头、菜单、主内容区、录制模块以及具备标签和层级证据的控件。先按字段和父链区分同名内容，在画板间复用同一选择器时再核对实际选中项。页面的业务数据仍由 HTML 决定。

- 任务页 `59971:25405` 的页头为 698 × 40，工作台 `59971:17970` 为 698 × 70，消息中心 `62075:145402` 为 698 × 48。共用的页头按导航状态切换。在 DOM 无法区分时，冲突值记入 `withheld`，禁止将某一页的取值扩散至其他页面。
- 两个同父级的「配置」若仍并列，`selected` 保持为空，只有全部候选都支持的同值属性可用。父级或顺序不同的重复项保留各自的证据。
- 具备标题、正文和确定按钮结构的普通确认框可取 UI KIT 单、双按钮及明暗变体。需要确定按钮主次和背景。图标、输入框或主次不明时保留待核对状态。确认框不借用背景页标题。
- 样式由原稿中可转换的可见属性生成，缺少图层证据的控件使用有来源的通用角色值。`layerEvidence.resolved` 是具有具体图层属性的控件数，不能代表已通过视觉审核。导航图标按[图标目录](../standards/icons.md)复用原始整组路径。

两份示例分别涵盖任务和工作台的有标注原型，以及不依赖任何 Pad 标注的设置、消息中心和标签统计。`tests/check_examples.py` 额外核验实际浏览器内的页头高度、录制实例 ID、确认框几何与按钮颜色、导出事件和歧义保留。

## 添加业务路径

`--cases` 接受本地 JSON。参考 [示例案例](../examples/journeys.json)。每个选择器在其前置状态中必须唯一。脚本支持 `click`、`check`、`uncheck`、`select`、`fill`、`press`、`hover`、`waitFor` 和 `assertText`。需要内容时传字符串 `value`。可配置 `limits.states`、`limits.actions`、`limits.depth`、`limits.settleMs` 与 `viewports`。业务数据和测试值均保存在调用方指定的私有目录。

```json
{
  "journeys": [{
    "name": "取消结束",
    "steps": [
      {"kind":"click","selector":"#end"},
      {"kind":"assertText","selector":"#dialogtitle","value":"结束任务"},
      {"kind":"press","selector":"#cancel","value":"Escape"}
    ]
  }],
  "viewports": [{"width":600,"height":960},{"width":1150,"height":768}]
}
```

可选 `bindings` 将 `source-journeys.json` 中的完整状态指纹映射到经人工比对的画板 ID。上一版指纹失效、界面隐藏、父级矛盾、越界或不存在时会停止。不要为消除歧义盲选第一项。对自己维护的原型，可以用 `data-pad-title`、`data-pad-source`、`data-pad-parent` 或 `data-pad-role` 明示原有语义。不要为了通过检查编辑用户的输入文件。

可选 `layerBindings` 进一步按「状态指纹 → 当前可见选择器 → 源图层 ID」指定局部取值。先确认画板和控件类型。每个 ID 必须在唯一选中的可见子树中。自己维护的原型还可以用 `data-pad-layer`。不接受旧状态、隐藏层、其他画板、角色不符或互相矛盾的提示。使用 `coverage.unvisited` 中的原始选择器在对应前置状态执行 `fill`，仅检查文字或点击不会计为已填写。

## 证据和边界

| 文件 | 审查内容 |
|---|---|
| `manifest.json`、`source-ast.json`、`source-state-*.json` | 原始摘要、实际 DOM、可见字段、状态与计算样式 |
| `scope.json`、`source-journeys.json`、`states.json` | 入口、候选操作、前置路径、未覆盖原因、禁用项与状态指纹 |
| `retrieval.json`、`instances.json`、`masters.json`、`evidence.json` | 原始候选、完整选中树的证据、实例覆盖、母版和未解决的外部引用 |
| `route-design-plan.json`、`mapping.json`、`component-evidence.json`、`sample-plan.json` | 每个状态及控件使用的 ID、来源、范围、变体、取值与适配限制 |
| `layer-evidence.json` | 逐状态和选择器的原稿树、具体图层 ID、父级、母版、变体、记录摘要、可用属性及选择原因。交付前从当前知识库重算并复核 |
| `composition.json`、`design-journeys.json`、`design-qa.json`、`viewports.json` | 样式插入位置、复测证据、几何检查和多视口结果 |
| `source-journeys/`、`design-journeys/`、`viewports/` | 应实际查看的本地截图 |
| `delivery.json` | 文件摘要、状态和路径总数、审核状态及待核实项 |

内置自动扫描以普通 DOM、语义控件和单文件路由为主。复杂绘图、非标准事件、跨页外链、依赖后端的行为、Shadow DOM 与 iframe 需要按输入扩展。若真实功能依赖外部数据，保留缺口并说明。自动检查不证明所有未知交互都已发现，不生成审批签名。
