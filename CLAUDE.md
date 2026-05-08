# 隧道衬砌图像全景拼接 - Claude Configuration

## Project Overview
复现论文《基于深度学习的隧道衬砌表观裂缝检测与定量评价方法》4.3节拼接算法。
核心模块: image_stitching.py (SIFT+FLANN+RANSAC+高级融合)
高级融合: DpSeamFinder接缝寻找 + MultiBandBlender多频段融合 (cv2.detail)

## Architecture
- Language: Python 3.7+, OpenCV 4.5+
- External: 图片矫正模块 (独立项目, sys.path 惰性导入)
- Entry: image_stitching.py (核心), batch_stitch_improved.py (改进版)
- Alternate: comparison/ 下 stitch_opencv.py, stitch_cylindrical.py (对比方案)

## Non-Obvious Constraints

### 矫正模块交互
- config.yaml 使用相对路径, 调用前必须 `os.chdir()` 到矫正模块目录, 用 try/finally 还原工作目录
- 矫正模块路径: `E:\研究生\毕业相关\大论文\代码\第一步技术选型\图片矫正模块`
- 矫正输出尺寸极大 (6000x9000+), CORRECTION_MAX_WIDTH (默认1200) 控制拼接前缩放, 不缩放则 SIFT OOM
- USE_CORRECTION 开关在 StitchingConfig 中, 默认关闭

### 中文路径 & 文件名
- 所有图片都要重新排序，重新用阿拉伯数字，由小到大表示图片拍摄的先后顺序。
- 所有 imread/imwrite 必须用 `np.fromfile + cv2.imdecode` / `cv2.imencode + tofile`, 绕过 OpenCV 不支持中文路径


### 算法陷阱
- 顺序拼接是累积式的, 单应性矩阵误差逐对传播, 图越多越偏
- SIFT 在超大图 (宽>8000px) 上会 OOM, 需控制输入尺寸
- 隧道纹理重复区域 (如下段底部) 会产生误匹配, batch_stitch_improved 用区域掩码只取上 75% 区域做特征检测
- warp_and_blend 对异常单应性有保护: 输出面积>输入面积10倍或单边>30000px 视为匹配失败

### 配置预设
- `StitchingConfig.get_preset('tunnel')` 开启全部高级功能 (多频段+接缝+光束平差)
- `default` 开启多频段+接缝，关闭光束平差; `fast` 关闭全部高级功能

### 高级融合管线 (cv2.detail)
- `USE_MULTIBAND_BLEND=True` 启用 MultiBandBlender (Laplacian金字塔)，消除色差和接缝
- `USE_GRAPH_CUT_SEAM=True` 启用 DpSeamFinder 接缝寻找（GraphCut在4.11有bug，降级为Dp）
- `USE_BUNDLE_ADJUSTMENT=True` 全局光束平差（预计算所有H后再优化，消除累积误差）
- 三个开关独立，任何一项失败自动降级到原有 blend_images()
- GraphCutSeamFinder 在 OpenCV 4.11 有 assert 失败问题，已改用 DpSeamFinder

## 输出图片分析规则（强制）

每当流水线产出图片（拼接结果、中间可视化、匹配图等），**必须**执行以下流程：

1. **调用 image-result-analyzer 子 agent 分析** — 将输出图片路径交给 `image-result-analyzer` 子 agent，由其对拼接质量、对齐误差、融合瑕疵、色差等方面进行客观分析。
2. **主 agent 读取分析结果** — 子 agent 返回后，主 agent 阅读其分析报告。
3. **差距评估** — 基于分析结果，对照项目目标（论文 4.3 节拼接算法要求：无重影、无缝过渡、几何对齐准确）评价当前结果与目标的差距。
4. **问题清单** — 按重要性从高到低列出具体问题（如：重影 > 几何偏移 > 色差 > 接缝可见度），给出改进方向。

**注意**：此规则适用于所有视觉输出，包括但不限于最终全景图、中间步骤可视化、特征匹配图、对比实验结果。不得跳过此分析步骤。

## Anti-Patterns
| Wrong | Right |
|-------|-------|
| cv2.imread 读中文路径 | np.fromfile + cv2.imdecode |
| 修改矫正模块源文件 | 通过 sys.path + 惰性导入封装 |
| 矫正后直接拼接原始输出 | 先缩放到 CORRECTION_MAX_WIDTH |
| 忘记 chdir 还原 | try/finally 包裹所有 chdir |
| 对超大图直接跑 SIFT | 先 resize 到合理尺寸 |

## File Map
### 根目录 - 主干代码
- image_stitching.py: 核心流水线 (StitchingConfig / FeatureDetector / FeatureMatcher / ImageStitcher)
- correction_module1.py: 矫正模块封装 (correct_images / correct_single_image)
- batch_stitch_improved.py: 改进版主入口 (区域掩码特征检测 + 更严 RANSAC)
- stitch_corrected.py: 矫正+拼接流水线
### comparison/ - 对比方案
- stitch_opencv.py: OpenCV 内置 Stitcher 对比方案
- stitch_cylindrical.py: 圆柱投影方案
- batch_stitch.py: 原始批量拼接 (改进前)
### scripts/ - 辅助脚本
- quick_start.py: 快速开始
- visualize_matches.py: 特征匹配可视化
- 图片排序.py: 微信图片按序号排序重命名
- 可视化匹配.py / 多图拼接.py: 简单测试脚本
### tests/ - 测试
- test_bei18.py: 北18隧道拼接测试
### docs/ - 文档
- IMPLEMENTATION.md, USAGE.md: 实现与使用说明
- docs/skills/: Claude skill 元数据文档
