import os
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
from image_stitching import ImageStitcher, StitchingConfig

# =====================================================================
# 配置区域 - 只需修改这里即可
# =====================================================================

# 图像文件夹
image_folder = "./sorted_images-1/"
output_folder = "./output/"

# 选择预设配置（改这一行即可切换）
# 可选: 'default', 'low_overlap', 'high_precision', 'fast', 'noisy', 'tunnel'
config = StitchingConfig.get_preset('high_precision')

# 或者查看所有可用预设:
# StitchingConfig.list_presets()

# =====================================================================

# 获取所有图像文件（按文件名排序）
image_files = sorted([
    os.path.join(image_folder, f)
    for f in os.listdir(image_folder)
    if f.endswith(('.jpg', '.png', '.jpeg'))
])

print(f"找到 {len(image_files)} 幅图像")

# 创建拼接器（使用预设配置）
stitcher = ImageStitcher(config)

# 执行拼接
result = stitcher.stitch_images(image_files)

if result is not None:
    # 确保输出文件夹存在
    os.makedirs(output_folder, exist_ok=True)
    
    output_path = os.path.join(output_folder, "panorama-2.jpg")
    success = cv2.imwrite(output_path, result)
    
    if success:
        print(f"✅ 全景图已保存：{output_path}")
    else:
        print(f"❌ 保存失败，请检查路径：{output_path}")
else:
    print("❌ 拼接失败，没有生成结果")