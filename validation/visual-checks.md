# 离线预览与 Figma 的图像复核

本轮对比的是 `knowledge/index.html` 根据原始图层绘制的画板。它和处理新原型时的 `design.html` 是两种不同产物。原型有自己的业务内容和走查记录。

| 画板 | 两图尺寸 | 全图比较像素 | 单通道差值超过 12 的像素 | 占比 | RGBA 平均绝对差（0–255） |
|---|---:|---:|---:|---:|---:|
| [任务 · 开始录制](previews/59971-25405.png) | 768 × 1150 | 883,200 | 40,819 | 4.62% | 2.57 |
| [工作台](previews/59971-17970.png) | 561 × 1180 | 661,980 | 46,391 | 7.01% | 2.87 |

两组均未通过差异比例不高于 0.5% 的检查。使用 Chromium 156.0.8078.79。原始工作台画板为 768 × 1616，预览输出使用 Figma 返回的等比例缩略图尺寸。每个像素取 RGBA 四通道的最大绝对差与 12 比较，均值单独按全部通道计算。没有排除任何区域。可见差异包括已脱敏字段、字体替代和抗锯齿、动图帧、光影及缩放。不同平台和捕捉时刻会影响实际数字。

上面两张图来自仓库中的公开脱敏图层。原始 Figma 截图与差异热图只保存在本地，热图也可能暴露原文。整库可打开性、同源组件测试与这两张图的像素核对各自独立。此记录不代表已经审核了所有画板的视觉一致性。

## 复现步骤

从 Skill 根目录运行。`tools/snapshot.mjs` 只接受当前库中的画板或图层 ID，使用离线浏览器。建议在私有虚拟环境安装 Pillow，用于 PNG 测量。下载同尺寸原稿时保持透明度并保存在本地。每次运行使用新的 PNG 路径。

```sh
python -m pip install Pillow
node tools/snapshot.mjs 59971:25405 .private/check/tasks.png
node tools/snapshot.mjs 59971:17970 .private/check/workbench.png 561 1180
python validation/compare.py .private/original/tasks.png .private/check/tasks.png --threshold 12 --max-ratio 0.005 --diff .private/check/tasks-diff.png
python validation/compare.py .private/original/workbench.png .private/check/workbench.png --threshold 12 --max-ratio 0.005 --diff .private/check/workbench-diff.png
```

结果含两份文件的 SHA-256、遮罩、比较范围、误差和通过状态。超出阈值时返回失败。若另行比较脱敏以外的区域，可用 `--mask-json` 指定闭区间矩形数组 `[[x1,y1,x2,y2], …]`。单独报告遮罩范围、依据和结果。禁止为了通过验收而扩大遮罩或替换原稿。

## 已检查的渲染细节

- 逐项解码原生节点的填充轮廓和描边，保留矢量网络中的局部圆角。实例按绑定节点和实际尺寸、路径及描边参数检验后复用。
- 按变换矩阵画角度渐变，逐区读取多色矢量。使用前景模糊与投影的组合，半透明卡片按原稿扣除背后的投影。
- 验证录制按钮的三条路径与红色填充、车后光环、出车按钮的轮廓和车辆的组合效果。运行 `node tools/check_viewer.mjs` 检查回归，运行 `node tools/audit_viewer.mjs` 遍历所有画板、组件和组件集。
