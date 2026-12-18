# 设计标准与证据

使用 [原稿目标](figma-link-input.json) 的页面和有序根节点作为唯一范围。[入口分类](figma-link-catalog.md)逐个列出原始入口与范围，链接到[分区拆解](../pad/组件终极形态/README.md)和[源组件库](../pad/源组件库/README.md)。[应用取值](application-token-index.json) 每一项包含命名空间、页面、源 ID、属性名、记录 SHA-256 和转换后的 CSS 值。值变动后须重新审查对应的界面与状态。

优先使用具体实例和它的覆盖值，再查该页面的当前定义、已审核标准、说明文档和统计观察。UI KIT 的控件与 UI Design 的实际用例分别记录。保留差异、缺失和不可解析项。没有审核人及其证据的记录只作为设计参考。

## 应用图标

在[图标目录](icons.md)中按图形、名称和源节点查找。[机器索引](icon-index.json)覆盖 90 个小画板、39 个组件变体、7 个导航图标和 1 个录制图形。129 项提供独立 SVG，另有 5 项依赖背景模糊、2 项含文字、1 项含媒体。后 8 项在离线查看器保留源图层。全部条目均已计入原稿总数。

在完整仓库执行 `python tools/build_icons.py --verify` 可用离线浏览器重绘、逐图解码、检查可见像素并比对文件。`python tools/verify_knowledge.py --quick` 可在无浏览器的环境检查范围、逐个文件摘要和子图层归属。更新原稿、索引与浏览页数据后，运行 `python tools/build_icons.py` 重建派生文件。

## 九组字段

`python tools/query_standard.py drafts 60120:96078 --group paint` 返回 `native` 原始设计字段及 `effective` 实际显示取值。省略 `--group` 可查看九组。`field-groups.json` 维护原生字段，`tools/query_standard.py` 维护显示字段。实例展开层可能只有显示取值。

| 组 | 应对照的内容 |
|---|---|
| `identity` | 命名空间、节点、页面、父级、来源和可见性 |
| `geometry` | 尺寸、坐标、约束、变换、翻转 |
| `layout` | 自动布局、内边距、间距、换行、网格和裁切 |
| `paint` | 纯色、渐变、描边、透明度、圆角、阴影 |
| `typography` | 字体、字重、字号、行高和单位、字距、对齐和富文本 |
| `bindings` | 样式 ID、变量、别名、集合及模式。未收录的变量定义不能据显示色反推 |
| `component` | 母版、实例、组件属性、变体、实例覆盖 |
| `interaction` | 触发、动作、目标、过渡、时间及浮层行为 |
| `vector` | 轮廓、分色、几何 Blob、蒙版、导出参数，增加 `--paths` 可读取实际路径 |

## 版本核对

1. `figma-link-input.json` 记录提供的同一文件两个页面。分卷按原始顺序合并，整包及画布分别绑定 SHA-256，压缩项通过 CRC 校验。本地副本含不透明来源标记，故 `verifiedFileKey` 为 `false`。文件对应关系另由在线 Figma 的逐节点 ID、父级、顺序及尺寸比对确认。
2. 每个 `treeSha256` 由在线页面独立遍历取得。以 DFS 前序排列 `[nodeId, parentId, resolvedType]`，将数组按紧凑 UTF-8 JSON 编码后计算 SHA-256。导入按每棵树复核，一项移动或错序都会失败。
3. `resource-digests.json` 固定发布版源分区及资源表。`media-allowlist.json` 和 `instance-media.json` 的键是 Figma 内容地址，值是原始字节 SHA-256。`pad/images.json` 的 `sha256` 标识实际发布字节。去除元数据时另存 `sourceSha256` 绑定原始文件。
4. `python tools/publish_knowledge.py` 从已归档的分区重建索引、目录及应用取值，`python tools/build_viewer.py` 重建浏览页数据。源分区发生变化后，也要重新运行 `python tools/knowledge.py build`。原始文件、未脱敏导出和 SQLite 不进入 Git。
5. `python tools/build_reference_index.py` 重建分区、组件及目录文档。使用 `python tools/build_reference_index.py --verify` 逐份检查来源、统计、文档和相对链接，并确认所有记录都归入了对应分区。
