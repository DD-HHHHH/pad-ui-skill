# Pad 离线设计知识库

[原稿目录](directory.md) · [浏览页](index.html) · [机器清单](catalog.json) · [范围校验](coverage.json) · [组件集](sets.json) · [标准字段](../standards/README.md)

下载整个仓库后，用新版 Chrome、Edge 或 Safari 打开本目录的 `index.html`。页面只读取本地的脚本、资源和数据。默认展示一张任务列表画板。输入标题会检索子层文字，输入完整 ID 可以跨页精确定位。点画面查看图层、上级与属性，切到「关联」查看母版、变体、实例和交互目标。「复制查询命令」可以继续查原始记录。隐藏图层默认不作为候选。浏览器显示的是根据图层参数绘制的参考预览，字体回退、混合模式、裁剪、阴影、渐变和动画需要与 Figma 核对。

## 收录边界

两个入口属于同一个文件。使用 `文件键 + 页面命名空间 + 节点 ID` 定位，保留相同标题和各自的父级。重复提供的 UI KIT 链接只计算一次。版本以 [原稿范围清单](../standards/figma-link-input.json) 中的导出时间、文件摘要和各分区树摘要为准。

| 页面 | 命名空间 | 一级入口 | 子节点 | 原生记录含页面 | 展开的实例子层 | 组件集 | 组件含变体 | 实例 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [UI Design](https://www.figma.com/design/lUJkb9uPihWaURQ6WTC9mk/arena_pad?node-id=59711-115883) | `drafts` | 37 | 84,456 | 60,926 | 23,531 | 20 | 111 | 8,309 |
| [UI KIT](https://www.figma.com/design/lUJkb9uPihWaURQ6WTC9mk/arena_pad?node-id=144411-31425) | `components` | 11 | 3,608 | 3,352 | 257 | 17 | 194 | 158 |
| 合计 |  | 48 | 88,064 | 64,278 | 23,788 | 37 | 305 | 8,467 |

- UI Design 中的 `142724:47123`（Section 3）连同所有下级均已排除。Section 1、内嵌分区、修改稿和直接放在页面上的零散节点仍然可查。
- 合计 88,066 条记录，包含两个页面节点。`I…;…` 是 Figma 所显示的实例内图层，原生节点和展示层通过父子关系合并，避免重复统计同一个原生节点。
- 页面或分区下的 404 个直属 Frame 包括 198 张宽 768、高至少 1000 的整屏候选、105 个模块、90 个小图标以及 11 个 UI KIT 规范入口。小图标按宽高均不超过 64 判定。以上分类便于检索，具体业务含义仍由节点树决定。
- 2,260 个实例的母版在收录范围内。其余 6,207 个实例引用 185 个范围外母版。保留显示子层、覆盖值和可用引用，不将外部定义补入库。交互原始字段和 10 个范围外目标 ID 仍可查询。
- 99 个唯一图片引用中 84 个随库提供，15 个仅有本地索引。公开资源清除示例身份、示例车牌、日志、主机信息和非显示图片元数据。保留 1,619 条发生脱敏的节点标识及字段名，见 `pad/snapshot.json`。预览中「已脱敏」或「本地素材」仅用于标记。
- 65 个多色矢量按区域保存填充。两个搜索框内的矢量图层经 Figma 回查，路径、填充轮廓、描边轮廓均为空。10 条位置或尺寸异常的原始几何记录保留空值和 Figma 实际读出的零尺寸，具体 ID 见 `coverage.json`。不要补画不存在的内容。

## 常用查询

在 Skill 根目录执行。索引构建和查询只依赖 Python 3.10+ 标准库。首次构建后可离线使用，`.private/knowledge.sqlite` 是可删除的本地缓存。

```sh
python tools/knowledge.py build
python tools/knowledge.py find --ns drafts --title 配置 --kind SECTION
python tools/knowledge.py find --ns drafts --parent 59971:25404 --kind FRAME --visible --limit 8
python tools/knowledge.py find --ns components --title 按钮组件 --kind COMPONENT_SET
python tools/knowledge.py show drafts 59971:25405 --tree --with-masters
python tools/knowledge.py show drafts 'I59971:25407;59971:16888'
python tools/knowledge.py where-used drafts 59971:16824
python tools/knowledge.py show components 144411:33053
python tools/query_standard.py drafts 60144:17810 --group vector --paths
python tools/knowledge.py export .private/pad-entries.zip
python tools/verify_knowledge.py
python tools/build_viewer.py --verify
```

`find` 可组合 `--ns`、`--node`、`--title`、`--keyword`、`--page`、`--root`、`--category`、`--parent`、`--kind`、`--used-by`、`--visible` 和 `--origin native|expanded`。`--limit -1` 返回全部。精确标题与关键词检索分开，别名只扩展关键词。`show --tree` 保留原稿子层顺序，`--with-masters` 再附带范围内直接引用的母版子树。默认发现同名候选时都列出。`export` 生成入口级 JSON 和 Markdown 目录包，完整子树由分区和查询命令提供。

## 追溯与复核

| 文件 | 内容 |
|---|---|
| `../pad/layers/*.jsonl.gz` | 每行一个公开源记录，原生字段、`children`、`effective` 并存。记录 SHA-256 按解压后的单行 UTF-8 字节计算，不含换行 |
| `../pad/{blobs,vectors,outlines}.json.gz` | 引用到的原始几何、矢量路径、布尔运算轮廓 |
| `../pad/images.json` | 图片内容地址、发布字节 SHA-256、可用位置和全部引用 ID |
| `sources.json`、`sets.json` | 一级分区统计、组件集及变体 ID |
| `entries.json.gz`、`entries.tar.gz` | 767 个主要页面、分区、画板、组件集和组件的索引及按 ID 组织的 Markdown 条目 |
| `samples.json.gz`、`definitions.json.gz` | 画板、可见字段、尺寸、实例、资源和组件属性 |
| `relations.json.gz`、`assets.json.gz` | 母版反查、交互目标、素材引用 |
| `observations.json.gz` | 可见属性的统计样本，仅供检索 |
| `data.js` | 离线浏览视图的压缩投影，基于同一版记录生成 |

`verify_knowledge.py` 对比源分区、每行 SHA-256、每棵树的有序 ID 和父级、类型总数、索引、引用、多色路径、几何和图片，并在临时目录重建派生索引核对。`--quick` 只运行摘要、图片和典型查询检查。`build_viewer.py --verify` 单独检查浏览页投影。资料完整性与设计审核分开记录。
