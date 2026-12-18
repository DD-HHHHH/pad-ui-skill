# Arena Pad 原稿资源

| 查找目标 | 入口 |
|---|---|
| 页面和业务状态 | [48 份原稿拆解](组件终极形态/README.md) |
| 变体属性、覆盖和使用位置 | [源组件库](源组件库/README.md) |
| 尺寸、色彩、间距和字体 | [设计标准](设计标准.md) · [CSS 变量](assets/pad-tokens.css) |
| 完整图标与原始路径 | [图标目录](../standards/icons.md) |
| 离线浏览和字段检索 | [知识库使用说明](../knowledge/README.md) |
| 文件身份、节点顺序和来源复核 | [解码说明](../core/full-decode-status.md) |

例如要还原有任务时的录制区，先在[任务列表](组件终极形态/59971-25404.md)区分开始录制与录制中，再对照[录制母版](源组件库/59971-17194.md)的具体变体。以下命令在仓库根目录执行。

```sh
python tools/setup_skill.py --prepare --index-only
python tools/knowledge.py show drafts 59971:25419 --tree --with-masters
python tools/knowledge.py show drafts 59971:26272 --tree --with-masters
python tools/knowledge.py where-used drafts 59971:17194
```

资源来自指定的 UI Design 和 UI KIT。Section 3 及其所有下级已排除。公开快照保留脱敏标记，图片文件按内容地址去重。引用本地素材时参考[私有恢复说明](../tools/figma-exporter/README.md)。真实业务数据来自调用者提供的原型。
