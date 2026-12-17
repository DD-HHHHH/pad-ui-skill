# Pad UI Skill

[原稿目录](knowledge/directory.md) · [查询指南](knowledge/README.md) · [校验结果](knowledge/coverage.json) · [设计标准](standards/README.md)

本仓库收录 Arena Pad 的 UI Design 和 UI KIT。48 个一级入口合计 88,066 条记录，包含两个页面、305 个组件和 37 个组件集。UI Design 中的 Section 3 已整棵排除。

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
