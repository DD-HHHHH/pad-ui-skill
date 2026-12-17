# Pad 跨端复用与来源审核

一般交互原型请走[整份 HTML 流程](prototype.md)。这里用于已有真实审核资料、需要同时复用原生实例或工程组件的项目。未确认的设计仅作参考。批量收录、浏览器回放或合成测试都不产生审核结论。

## 选取真实节点

1. 确认交付目标、业务数据和允许更改的字段。UI Design 和 UI KIT 同属一个文件，分别为 `drafts` 和 `components`。先读页面、父链、实例覆盖、尺寸、变体和可见状态。保留所有同名候选。
2. 还原既有应用时优先采用实际页面和它的覆盖值。需要通用控件时查找对应 UI KIT 的具体变体。原生布局选可见 `FRAME`，母版选可见 `COMPONENT`。组件集只用于查找，不能代替具体变体。
3. 执行下面的命令，从任务页的原始页头实例生成一个**未审核**的私有资料夹。指定多个实例时重复 `--target`。原文件和图层保持不变。

```sh
python tools/evidence.py show drafts 59971:25405
python tools/evidence.py show components 144411:33053
python tools/evidence.py init drafts 59971:25405 .private/review --target header=59971:25406
```

该例定位到页头母版 `59971:16768`。跨变体替换用 `--target 业务ID=原实例ID,拟用母版ID`。若原母版来自范围外，必须明确选择已核对的范围内母版才能生成替换提案。默认 `allowSwap` 为假。只有替换经确认后才能在布局映射中开启。不会按名称导入外部组件。

## 填写私有资料

| 文件 | 内容 |
|---|---|
| `request.json` | `outputs` 可用 `figma`、`react`、`vue`、`html`。`components` 每项包含业务 ID、源命名空间、节点 ID、状态、原始变体字典和 `businessSlots`。每个组件 ID 只能出现一次 |
| `catalog.json` | 可用母版的具体 ID、原名、记录摘要和来源链接。可填审核过的 `aliases`。`slots` 只列允许替换的业务字段 |
| `mappings.json` | 按节点分别填写具体实现。布局记录与组件记录同时维护。浏览器端需 `webReviewed` 和 `webEvidence`，原生端需 `figmaReviewed` 和 `figmaEvidence`。填写真实佐证，例如带版本和原稿对照的评审记录 |
| `approvals.json` | 逐项核对 `edition`、`recordSha256`、`state`、`variant`、`slots`、`aliases` 和 `mappingSha256`。保留真实的 `reviewedBy` 与 `reviewEvidence`，不能给自己编造签字或用测试值代填 |

- 原生布局的 `figmaPlacements` 按业务 ID 保存原实例、父子索引路径、目标记录摘要、原母版和指定母版。必须位于选定布局内，目标不能重复。原生组件的 `figmaSlots` 从获准业务字段映射到母版内唯一且可见的文字图层名。例如页头的标题图层名是「任务」。对应的 `businessSlots` 必须提供字符串。
- 工程布局的 `webTree` 用 `layout` 或 `card` 作为容器，例如 `{"id":"page","kind":"layout","children":[{"component":"header"}]}`。每个业务组件只能放置一次。组件的 `kind` 必须在[共享模型](../packages/shared/model.mjs)内。`fixedProps` 锁定外观和实现配置。`webSlots` 将允许替换的业务字段映射到受支持的文案、值或结构化数据。业务字段无权直接指定样式。
- 保留已有数据、动作、权限和空状态。缺少相应实现时先补齐共享组件、样式和验收，再提交审核。切勿用一个近似控件消除阻塞。

## 核验与编译

修改映射会导致摘要失效。`digest` 只打印摘要，应由审核人将确认过的条目填回对应的审批记录。编译器读取一次输入，再将同一组数据交给 Python 对照 SQLite 原始记录校验。输出文件必须是新路径。

```sh
python tools/evidence.py digest .private/review/mappings.json
python tools/evidence.py verify .private/review/approvals.json .private/review/mappings.json --catalog .private/review/catalog.json --request .private/review/request.json
node tools/compile.mjs .private/review/request.json .private/review/catalog.json .private/review/approvals.json .private/review/mappings.json .private/review/output.json
python tools/check_plan.py .private/review/output.json
```

`ready: false` 时读取 `blockers` 并处理实际原因，不使用旧产物冒充本次结果。通过时 `plan` 遵循 [Design Plan 结构](design-plan.schema.json)。`check_plan.py` 只核验结构与源记录身份。脚本无法认证评审人的身份或结论。

- `outputs.figma` 供原生复用插件读取。保持可编辑布局、变量和实例链接。需要在 Figma 中检查实际字体、约束、状态和交互。
- `outputs.web.components` 给 React 和 Vue 的 `Pad` 组件，两个适配器共享 `packages/shared/style.css` 和状态模型。可参考 [示例应用](../examples/demo.mjs)。
- `outputs.html` 是同一组件树的独立 HTML 字符串，通过 `pad-action`、`pad-change` 事件传出操作。这一步不会自动添加用户的业务应用逻辑。已有交互 HTML 走原型流程。

正式验收参考[清单](../validation/acceptance.md)。验证整个库发布声明时，用 `python validation/release_gate.py 真实报告.json`。示例 [release-report.example.json](release-report.example.json) 故意保留未验证状态。全库统计的范围有重叠，198 个整屏候选属于 404 个画板，297 个变体属于 305 个组件。
