# Pad UI Skill

[安装到 Codex](INSTALL.md) · [Skill 入口](SKILL.md) · [走查流程](core/prototype.md) · [原稿目录](knowledge/directory.md) · [查询指南](knowledge/README.md) · [校验结果](knowledge/coverage.json) · [设计标准](standards/README.md)

本仓库收录 Arena Pad 的 UI Design 和 UI KIT。48 个一级入口合计 88,066 条记录，包含两个页面、305 个组件和 37 个组件集。UI Design 中的 Section 3 已整棵排除。

| 从哪里开始 | 可以查到什么 |
|---|---|
| [组件终极形态](pad/组件终极形态/README.md) | 48 份原稿拆解，按页面、分区和直属顺序排列 |
| [源组件库](pad/源组件库/README.md) | 组件属性、布局、母版、变体及每个分区的实例示例 |
| [任务列表](pad/组件终极形态/59971-25404.md) · [录制](pad/源组件库/59971-17194.md) · [对话框](pad/源组件库/144411-32040.md) | 从一份业务页面回查应用组件和 UI KIT 规范 |
| [应用与设计规范](pad/设计标准.md) | Pad 设计尺寸、色值、字体、状态以及原稿使用条件 |

<p>
  <a href="validation/previews/59971-25405.png"><img src="validation/previews/59971-25405.png" alt="任务列表与录制区的离线预览" height="405"></a>
  <a href="validation/previews/59971-17970.png"><img src="validation/previews/59971-17970.png" alt="工作台与出车收车操作的离线预览" height="405"></a>
</p>

上图由离线资源库绘制，示例信息已脱敏。查看[与 Figma 原图的差异和复核方法](validation/visual-checks.md)。

打开[图标目录](standards/icons.md)可按图形和原始节点选用 129 份独立 SVG。另有 8 项保留在图层库，需结合原有文字、媒体或背景查看。

## 使用 Skill

按[完整安装说明](INSTALL.md)安装仓库根目录，在 Codex 中通过 `$pad-ui-design` 调用。保留输入的业务数据与交互，按页面、模块和组件分层查找 Pad 原稿。先检查来源和歧义，再生成单文件 HTML，逐条回放到达的状态。

在完整检出目录试跑随库的可信示例，需要 Python 3.10+ 和 Node.js 22+。请为每次走查选择新的私有输出目录。

```sh
python tools/setup_skill.py --prepare
python tools/one_shot.py examples/pad-prototype.html .private/demo-01 --cases examples/journeys.json
python tools/one_shot.py examples/operations.html .private/demo-02
python tests/check_examples.py .private/demo-01 .private/demo-02
```

查看 `.private/demo-01/design.html` 和 `delivery.json`。浏览器回放结果与人工确认的范围分别记录，未确认的映射需按[验收清单](validation/acceptance.md)复查。用户原型、截图和审批资料请保留在本地。

第一份示例包括工作台、任务、录制、弹窗和两张同名配置稿。第二份直接使用普通 HTML，通过标题和字段匹配设置、消息中心及标签统计。生成的 `layer-evidence.json` 可逐个控件核对来源。页面共用选择器时，只有实际可区分的状态才采用不同取值。

已有正式审核资料时，可按[跨端复用协议](core/design-protocol.md)生成同源的 Figma 计划和 React、Vue、HTML 组件模型。日常走查无需准备审批包。

## 离线浏览与查询

下载整个仓库，打开 `knowledge/index.html` 可按中文标题和节点 ID 搜索、查看画板、检查实例并反查母版。查询原始图层使用 Python 3.10 及以上版本。

```sh
python tools/knowledge.py build
python tools/knowledge.py find --ns drafts --title 配置 --kind SECTION
python tools/knowledge.py show drafts 59971:25405 --with-masters
python tools/knowledge.py where-used drafts 59971:16824
python tools/verify_knowledge.py
```

无需下载整份 Figma。原文件、个人信息及未公开的截图不随库发布。范围外母版仅保留引用，图片与覆盖边界见[知识库说明](knowledge/README.md)。

## 原稿维护与原生复用

[来源复核](core/full-decode-status.md) · [只读分批导出与本地图片](tools/figma-exporter/README.md) · [Figma 原生复用](packages/figma/README.md)

原稿体积过大时，可一次读取一个分区，或只取回 14 张获准在本地恢复的图片。公开仓库不含这些私有图片。无需下载原稿即可安装、检索和适配可信 HTML。
