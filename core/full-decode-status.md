# 原稿范围与可复核性

[入口和版本清单](../standards/figma-link-input.json)固定两个页面、原始压缩包与 `canvas.fig` 的 SHA-256，以及每个一级入口的有序树摘要。[覆盖统计](../knowledge/coverage.json)包含计数、空路径、异常尺寸与缺失母版。

## 双来源核对

- 使用 `.001` 到 `.022` 连续 22 卷，合并后校验 ZIP、文件摘要与画布摘要。另有重名重复分卷不参与拼接。没有将原始分卷或 Figma 文件提交到公开仓库。
- 通过 Kiwi 解码读取范围内的 64,278 条原生记录和 6,455 个几何数据块。离线归档不能独立证明在线文件键，所以 `verifiedFileKey` 保持为假。文件归属另通过指定的 Figma 页面、入口、实际节点和有序树对照。
- 对 UI Design 37 个一级入口和 UI KIT 11 个一级入口分批读取 88,064 个在线子节点。以节点 ID 和父链合并原生与实例展开层。包括两个页面节点后，合计 88,066 条。按每个入口深度优先序列的 `[节点 ID, 父级 ID, 类型]` 复算 SHA-256。指定的 Section 3 分区及所有下级都不在输出树内。
- 独立重新解码并与同批在线图层重建，比较图层、几何、图片清单、快照与可发布图片，91 个文件 SHA-256 一致。另用离线 Plugin API 模拟对象分 514 批往返验证，比较所有 88,064 条子记录的展示属性、2,009 组矢量路径和 114 组布尔轮廓，未发现差异。
- 公开版保留 99 个图片引用，其中 84 个有发布文件，14 个可由原稿持有人私下恢复。另 1 个属于其他页面区域引用的新版图，不提供原图。已脱敏字段和清除元数据的处理会影响公开记录的字节及预览内容。外部母版、实时数据和未授权字体不在库中。

## 持有同一版原稿时复核

一般使用只运行 `python tools/verify_knowledge.py` 和 `python tools/build_viewer.py --verify` 即可。离线完整重建需要 Python 3.10+ 和可用的 Zstandard 解压支持，可使用 zstd 命令行或支持 `zstdDecompressSync` 的 Node.js。先按[只读导出说明](../tools/figma-exporter/README.md)准备当前范围的 `.private/live`。使用新的输出目录。

```sh
python tools/import_fig.py "/path/to/source.fig" --out .private/stage
python tools/compare_export.py .private/live
python tools/build_resources.py --stage .private/stage --live .private/live --source "/path/to/source.fig" --out .private/reconstructed
```

使用分卷时，第一步传入首个 `.fig.001`，第三步的 `--source` 改为 `.private/stage/source.fig`。脚本拒绝不同版本的归档、错误页面、缺失批次和超范围内容。按真实原稿核查变化后才能更新范围与准入清单。公开数据不包含所有私有字段，自公开库模拟导出无法还原被清除的原始内容。

[图像复核记录](../validation/visual-checks.md)区分资源完整性和渲染精度。自动核验不产生真实设计审批。
