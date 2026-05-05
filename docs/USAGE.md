# 隧道衬砌图像拼接系统 - 使用指南

## 📋 目录

1. [环境配置](#环境配置)
2. [快速开始](#快速开始)
3. [详细使用说明](#详细使用说明)
4. [参数调优](#参数调优)
5. [常见问题FAQ](#常见问题faq)
6. [示例代码](#示例代码)

---

## 🔧 环境配置

### 系统要求

- **操作系统**：Windows 10/11, macOS 10.14+, Linux
- **Python版本**：Python 3.7+
- **内存**：建议8GB以上
- **存储**：至少500MB可用空间

### 安装依赖

#### 方法1：使用 requirements.txt（推荐）

```bash
# 安装所有依赖
pip install -r requirements.txt
```

#### 方法2：手动安装

```bash
# 核心依赖
pip install numpy>=1.19.0
pip install opencv-python>=4.5.0
pip install opencv-contrib-python>=4.5.0
```

### 依赖说明

| 依赖包 | 版本要求 | 用途 |
|--------|---------|------|
| numpy | >=1.19.0 | 数值计算、数组操作 |
| opencv-python | >=4.5.0 | 图像读取、显示、基础处理 |
| opencv-contrib-python | >=4.5.0 | SIFT、SURF等高级算法 |

---
##图片重命名
# 预览（先确认）
python sort.py "E:\研究生\毕业相关\大论文\代码\全景图拼接复现\未整理图片" -o "./sorted_images/" --dry-run

# 正式执行
python sort.py "E:\研究生\毕业相关\大论文\代码\全景图拼接复现\未整理图片" -o "./sorted_images/"


## 🚀 快速开始

### 30秒快速上手

```python
from image_stitching import ImageStitcher

# 1. 创建拼接器
stitcher = ImageStitcher()

# 2. 准备图像列表（按顺序）
image_list = [
    "image1.jpg",
    "image2.jpg",
    "image3.jpg"
]

# 3. 执行拼接
result = stitcher.stitch_images(image_list)

# 4. 保存结果
import cv2
cv2.imwrite("panorama.jpg", result)

print("拼接完成！")
```

### 运行测试代码

```bash
# 运行自带的测试代码
python image_stitching.py
```

这将：
1. 生成测试图像（保存在 `./test_data/` 目录）
2. 自动执行拼接
3. 显示结果

---

## 📖 详细使用说明

### 1. 数据准备

#### 图像格式要求

**支持格式**：`.jpg`, `.jpeg`, `.png`, `.bmp`

**图像要求**：
- ✅ 图像之间必须有**重叠区域**（至少20-30%重叠）
- ✅ 图像应按照**从左到右**或**从上到下**的顺序排列
- ✅ 图像尺寸可以不同，但建议保持一致
- ✅ 支持彩色图像和灰度图像
- ⚠️ 避免严重曝光差异
- ⚠️ 避免运动模糊

#### 推荐的图像采集方式

```
┌──────────────────────────────────────────────────┐
│           隧道衬砌图像采集示意                      │
├──────────────────────────────────────────────────┤
│                                                  │
│  图像1        图像2        图像3                  │
│  ┌───┐       ┌───┐       ┌───┐                   │
│  │ A │       │ B │       │ C │                   │
│  │   ├───┬──►│   ├───┬──►│   │                   │
│  └───┘   │   └───┘   │   └───┘                   │
│          └─────────┘                              │
│          重叠区域   重叠区域                       │
│                                                  │
│  要求：A∩B 和 B∩C 有足够的重叠特征                 │
│                                                  │
└──────────────────────────────────────────────────┘
```

### 2. 基础用法

#### 2.1 拼接两幅图像

```python
import cv2
from image_stitching import ImageStitcher

# 创建拼接器
stitcher = ImageStitcher()

# 读取两幅图像
img1 = cv2.imread("tunnel_1.jpg")
img2 = cv2.imread("tunnel_2.jpg")

# 拼接
result = stitcher.stitch_pair(img1, img2)

if result is not None:
    cv2.imwrite("result.jpg", result)
    print("拼接成功！")
else:
    print("拼接失败！")
```

#### 2.2 拼接多幅图像

```python
from image_stitching import ImageStitcher

# 创建拼接器
stitcher = ImageStitcher()

# 图像列表（按顺序）
images = [
    "tunnel_section_1.jpg",
    "tunnel_section_2.jpg",
    "tunnel_section_3.jpg",
    "tunnel_section_4.jpg"
]

# 顺序拼接
result = stitcher.stitch_images(images)

if result is not None:
    cv2.imwrite("full_panorama.jpg", result)
    print(f"拼接完成！全景图尺寸：{result.shape}")
```

#### 2.3 批量处理文件夹中的图像

```python
import os
import cv2
from image_stitching import ImageStitcher

# 图像文件夹
image_folder = "./tunnel_images/"

# 获取所有图像文件（按文件名排序）
image_files = sorted([
    os.path.join(image_folder, f)
    for f in os.listdir(image_folder)
    if f.endswith(('.jpg', '.png', '.jpeg'))
])

print(f"找到 {len(image_files)} 幅图像")

# 创建拼接器
stitcher = ImageStitcher()

# 执行拼接
result = stitcher.stitch_images(image_files)

if result is not None:
    output_path = os.path.join(image_folder, "panorama.jpg")
    cv2.imwrite(output_path, result)
    print(f"全景图已保存：{output_path}")
```

### 3. 高级用法

#### 3.1 自定义参数

```python
from image_stitching import ImageStitcher, StitchingConfig

# 创建自定义配置
config = StitchingConfig()

# 调整特征检测参数
config.SIFT_N_FEATURES = 5000  # 限制特征点数量
config.SIFT_CONTRAST_THRESHOLD = 0.03  # 降低阈值，检测更多特征点

# 调整匹配参数
config.MATCH_RATIO_THRESHOLD = 0.7  # 更严格的匹配筛选
config.MIN_MATCH_COUNT = 15  # 提高最小匹配点要求

# 调整RANSAC参数
config.RANSAC_REPROJ_THRESHOLD = 3.0  # 更严格的投影误差

# 使用自定义配置
stitcher = ImageStitcher(config)
result = stitcher.stitch_images(image_list)
```

#### 3.2 可视化特征匹配

```python
import cv2
from image_stitching import ImageStitcher

stitcher = ImageStitcher()

# 读取两幅图像
img1 = cv2.imread("image1.jpg")
img2 = cv2.imread("image2.jpg")

# 可视化匹配结果
vis_img = stitcher.visualize_matches(img1, img2)

if vis_img is not None:
    # 缩放以便查看
    h, w = vis_img.shape[:2]
    vis_img = cv2.resize(vis_img, (w//2, h//2))

    cv2.imshow("Feature Matches", vis_img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()

    # 保存可视化结果
    cv2.imwrite("matches_visualization.jpg", vis_img)
```

#### 3.3 数据格式检查

```python
from image_stitching import check_data_format

# 检查图像文件
image_path = "tunnel_image.jpg"

if check_data_format(image_path):
    print("✅ 图像格式正确")
else:
    print("❌ 图像格式检查失败")
```

#### 3.4 调试模式（查看详细信息）

```python
import logging
from image_stitching import ImageStitcher

# 启用详细日志
logging.basicConfig(level=logging.DEBUG)

# 创建拼接器（会输出详细调试信息）
stitcher = ImageStitcher()

# 执行拼接
result = stitcher.stitch_images(image_list)
```

---

## ⚙️ 参数调优指南

### 场景1：图像重叠区域较小

**问题**：匹配点数量不足，拼接失败

**解决方案**：
```python
config = StitchingConfig()
config.SIFT_CONTRAST_THRESHOLD = 0.02  # 降低阈值，检测更多特征点
config.MATCH_RATIO_THRESHOLD = 0.8  # 放宽匹配条件
config.MIN_MATCH_COUNT = 8  # 降低最小匹配点要求
```

### 场景2：图像质量较差（模糊、噪声）

**问题**：特征点质量差，误匹配多

**解决方案**：
```python
config = StitchingConfig()
config.USE_DENOISING = True  # 启用去噪
config.DENOISING_STRENGTH = 15  # 增强去噪强度
config.MATCH_RATIO_THRESHOLD = 0.7  # 更严格的匹配筛选
config.RANSAC_REPROJ_THRESHOLD = 3.0  # 更严格的投影误差
```

### 场景3：光照差异大

**问题**：拼接缝隙明显

**解决方案**：
```python
config = StitchingConfig()
config.USE_HISTOGRAM_EQUALIZATION = True  # 启用直方图均衡化
config.BLEND_WIDTH = 100  # 增大融合区域宽度
```

### 场景4：拼接速度慢

**问题**：处理大图像耗时过长

**解决方案**：
```python
# 方法1：缩小图像尺寸
import cv2
img = cv2.imread("large_image.jpg")
img = cv2.resize(img, (0, 0), fx=0.5, fy=0.5)  # 缩小到50%

# 方法2：限制特征点数量
config = StitchingConfig()
config.SIFT_N_FEATURES = 1000  # 限制最多1000个特征点
```

### 场景5：拼接结果有黑边

**问题**：全景图四周有黑色区域

**解决方案**：
```python
config = StitchingConfig()
config.CROP_BLACK_BORDER = True  # 启用自动裁剪
config.BLACK_THRESHOLD = 10  # 调整黑边判断阈值
```

---

## ❓ 常见问题FAQ

### Q1: 拼接失败，提示"匹配点数量不足"

**原因**：
- 图像重叠区域太小
- 图像特征不明显（如纯色区域）
- 图像质量差

**解决方法**：
1. 确保图像之间有至少20-30%的重叠
2. 降低 `MIN_MATCH_COUNT` 参数
3. 降低 `SIFT_CONTRAST_THRESHOLD` 参数
4. 检查图像质量，必要时进行预处理

### Q2: 拼接结果有明显错位

**原因**：
- 匹配点中包含误匹配
- RANSAC参数设置不当

**解决方法**：
1. 降低 `MATCH_RATIO_THRESHOLD`（更严格筛选）
2. 降低 `RANSAC_REPROJ_THRESHOLD`（更严格的投影误差）
3. 可视化匹配结果，检查是否有明显的错误匹配

### Q3: 拼接结果有明显的缝隙

**原因**：
- 融合算法参数不当
- 光照差异大

**解决方法**：
1. 增大 `BLEND_WIDTH` 参数
2. 启用直方图均衡化（`USE_HISTOGRAM_EQUALIZATION=True`）
3. 手动调整曝光补偿

### Q4: 处理速度太慢

**原因**：
- 图像分辨率过高
- 特征点数量过多

**解决方法**：
1. 缩小图像尺寸（建议宽度不超过1920像素）
2. 限制特征点数量（`SIFT_N_FEATURES=1000`）
3. 关闭不必要的预处理（如去噪）

### Q5: ImportError: No module named 'cv2'

**解决方法**：
```bash
pip install opencv-python opencv-contrib-python
```

### Q6: SIFT算法报错

**原因**：opencv-contrib-python未安装或版本不对

**解决方法**：
```bash
# 卸载旧版本
pip uninstall opencv-python opencv-contrib-python

# 安装兼容版本
pip install opencv-python==4.5.5.64
pip install opencv-contrib-python==4.5.5.64
```

### Q7: 内存溢出

**原因**：
- 图像数量过多
- 图像分辨率过高

**解决方法**：
1. 分批拼接（先拼接1-3，再拼接4-6，最后拼接两组结果）
2. 降低图像分辨率
3. 增加系统内存

---

## 💻 示例代码

### 完整示例：隧道衬砌全景图生成

```python
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
隧道衬砌图像拼接完整示例
"""

import os
import cv2
import logging
from image_stitching import ImageStitcher, StitchingConfig

def main():
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    # ============ 参数配置 ============
    # 图像文件夹
    image_dir = "./tunnel_images/"

    # 输出文件路径
    output_path = "./panorama_result.jpg"

    # 是否启用调试模式
    debug_mode = True

    # ============ 创建配置 ============
    config = StitchingConfig()

    # 根据需要调整参数
    if debug_mode:
        logging.basicConfig(level=logging.DEBUG)
        config.SIFT_N_FEATURES = 2000  # 限制特征点数量，加快速度

    # ============ 加载图像 ============
    logger = logging.getLogger(__name__)

    # 获取所有图像文件
    image_files = sorted([
        os.path.join(image_dir, f)
        for f in os.listdir(image_dir)
        if f.lower().endswith(('.jpg', '.png', '.jpeg'))
    ])

    if len(image_files) < 2:
        logger.error(f"至少需要2幅图像，当前只找到 {len(image_files)} 幅")
        return

    logger.info(f"找到 {len(image_files)} 幅图像")
    for i, f in enumerate(image_files):
        logger.info(f"  {i+1}. {os.path.basename(f)}")

    # ============ 执行拼接 ============
    logger.info("开始拼接...")

    stitcher = ImageStitcher(config)
    result = stitcher.stitch_images(image_files)

    # ============ 保存结果 ============
    if result is not None:
        cv2.imwrite(output_path, result)
        logger.info(f"✅ 拼接成功！")
        logger.info(f"   输出文件：{output_path}")
        logger.info(f"   图像尺寸：{result.shape[1]}x{result.shape[0]}")

        # 显示结果
        cv2.imshow("Panorama Result", result)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    else:
        logger.error("❌ 拼接失败！")

if __name__ == "__main__":
    main()
```

### 命令行工具

```python
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
命令行图像拼接工具
"""

import argparse
import os
import cv2
from image_stitching import ImageStitcher, StitchingConfig

def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='隧道衬砌图像拼接工具')
    parser.add_argument('input_dir', type=str, help='图像文件夹路径')
    parser.add_argument('-o', '--output', type=str, default='panorama.jpg',
                       help='输出文件路径 (默认: panorama.jpg)')
    parser.add_argument('--no-crop', action='store_true',
                       help='不裁剪黑边')
    parser.add_argument('--no-denoise', action='store_true',
                       help='不使用去噪')
    parser.add_argument('--debug', action='store_true',
                       help='启用调试模式')

    args = parser.parse_args()

    # 配置参数
    config = StitchingConfig()
    config.CROP_BLACK_BORDER = not args.no_crop
    config.USE_DENOISING = not args.no_denoise

    # 获取图像文件
    image_files = sorted([
        os.path.join(args.input_dir, f)
        for f in os.listdir(args.input_dir)
        if f.lower().endswith(('.jpg', '.png', '.jpeg'))
    ])

    if len(image_files) < 2:
        print(f"错误：至少需要2幅图像，当前只找到 {len(image_files)} 幅")
        return

    print(f"找到 {len(image_files)} 幅图像")

    # 执行拼接
    stitcher = ImageStitcher(config)
    result = stitcher.stitch_images(image_files)

    # 保存结果
    if result is not None:
        cv2.imwrite(args.output, result)
        print(f"✅ 成功！全景图已保存：{args.output}")
    else:
        print("❌ 拼接失败")

if __name__ == "__main__":
    main()
```

**使用方法**：
```bash
# 基础用法
python stitch_tool.py ./images/

# 指定输出文件
python stitch_tool.py ./images/ -o result.jpg

# 不裁剪黑边
python stitch_tool.py ./images/ --no-crop

# 启用调试模式
python stitch_tool.py ./images/ --debug
```

---

## 📞 技术支持

如遇到问题：
1. 查看日志输出（启用DEBUG模式）
2. 检查图像格式和重叠区域
3. 参考本文档的FAQ部分
4. 提交Issue并附上：
   - 错误信息
   - 图像示例（脱敏后）
   - 参数配置

---

**文档版本**：v1.0
**最后更新**：2025-01-14
