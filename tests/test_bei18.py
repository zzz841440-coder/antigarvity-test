#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
测试北18-3-27隧道图片拼接
使用临时文件夹解决中文路径问题
"""

import os
import re
import sys
import cv2
import logging
import shutil
import tempfile
import numpy as np
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 导入拼接模块
from image_stitching import ImageStitcher, StitchingConfig


# ============================================================
# 配置区域
# ============================================================

# 输入图片文件夹
INPUT_FOLDER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27"

# 输出路径（使用不含中文的路径）
# 使用用户目录作为输出位置
import os
OUTPUT_PATH = os.path.join(os.environ.get('USERPROFILE', r'C:\Users'), 'panorama_bei18_result.jpg')

# ============================================================
# 辅助函数：解决OpenCV中文路径问题
# ============================================================

def imread_chinese(path: str, max_size: int = 1024) -> np.ndarray:
    """
    读取包含中文路径的图片
    OpenCV的imread不支持中文路径，需要通过numpy辅助

    Args:
        path: 图片路径
        max_size: 最大边长，超过则等比缩小
    """
    # 直接使用np.fromfile读取文件
    img_array = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)

    # 如果图片太大，缩小尺寸
    if img_array is not None:
        h, w = img_array.shape[:2]
        if max(h, w) > max_size:
            scale = max_size / max(h, w)
            new_w = int(w * scale)
            new_h = int(h * scale)
            img_array = cv2.resize(img_array, (new_w, new_h), interpolation=cv2.INTER_AREA)

    return img_array


# ============================================================
# 排序函数
# ============================================================

def parse_wechat_filename(filename: str) -> tuple:
    """
    解析微信图片文件名，提取序号
    格式: 微信图片_时间戳_序号_总数.jpg
    返回: (序号, 时间戳)
    """
    pattern = r'微信图片_(\d{14})_(\d+)_(\d+)\.(jpg|jpeg|png|bmp)'
    match = re.match(pattern, filename, re.IGNORECASE)

    if match:
        timestamp = match.group(1)
        index = int(match.group(2))
        return (index, timestamp)

    return (999999, filename)  # 无法解析的放在最后


def prepare_images(input_folder: str, temp_folder: str) -> list:
    """
    准备图片：复制到临时文件夹并重命名为简单数字序号
    返回: 排序后的临时文件路径列表
    """
    if not os.path.exists(input_folder):
        print(f"错误: 文件夹不存在 - {input_folder}")
        return []

    # 创建临时文件夹
    os.makedirs(temp_folder, exist_ok=True)

    # 支持的图像格式
    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}

    # 查找图像文件
    image_files = []
    for filename in os.listdir(input_folder):
        ext = os.path.splitext(filename)[1].lower()
        if ext in image_extensions:
            full_path = os.path.join(input_folder, filename)
            index, timestamp = parse_wechat_filename(filename)
            image_files.append((index, timestamp, full_path))

    # 按序号排序
    image_files.sort(key=lambda x: x[0])

    print(f"找到 {len(image_files)} 幅图像，排序如下：")
    temp_files = []
    for i, (index, timestamp, src_path) in enumerate(image_files, 1):
        # 使用简单的数字命名
        temp_name = f"{i:03d}.jpg"
        temp_path = os.path.join(temp_folder, temp_name)

        # 使用numpy读取并保存到临时文件
        img = imread_chinese(src_path)
        if img is not None:
            cv2.imwrite(temp_path, img)
            temp_files.append(temp_path)
            print(f"  {i}. 序号={index} -> {temp_name}")
        else:
            print(f"  警告: 无法读取 {src_path}")

    return temp_files


# ============================================================
# 主程序
# ============================================================

def main():
    # 设置日志
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    print("="*70)
    print("隧道衬砌图像拼接系统 - 北18-3-27测试")
    print("="*70)
    print()

    # 创建临时文件夹（使用完全不含中文的路径）
    temp_folder = r"C:\temp_stitch_images"

    # 准备图片
    image_files = prepare_images(INPUT_FOLDER, temp_folder)

    if len(image_files) < 2:
        print(f"错误: 至少需要2幅图像，当前找到 {len(image_files)} 幅")
        return 1

    print()

    # 创建拼接器 - 使用隧道场景预设，并限制特征点数量
    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 5000  # 限制特征点数量以减少内存使用
    stitcher = ImageStitcher(config)

    print()
    print("="*70)
    print("开始拼接...")
    print("="*70)
    print()

    # 执行拼接
    try:
        result = stitcher.stitch_images(image_files)

        if result is None:
            print()
            print("拼接失败！")
            print()
            print("可能的原因：")
            print("1. 图像之间重叠区域太小")
            print("2. 图像质量较差（模糊、噪声）")
            print("3. 光照差异过大")
            print()
            return 1

    except Exception as e:
        print(f"拼接过程发生错误：{e}")
        import traceback
        traceback.print_exc()
        return 1

    # 保存结果
    try:
        cv2.imwrite(OUTPUT_PATH, result)
    except:
        # 如果保存失败，使用numpy保存
        import numpy as np
        cv2.imencode('.jpg', result)[1].tofile(OUTPUT_PATH)

    height, width = result.shape[:2]
    print()
    print("="*70)
    print("拼接成功！")
    print("="*70)
    print(f"输出文件: {OUTPUT_PATH}")
    print(f"图像尺寸: {width} x {height}")
    try:
        print(f"文件大小: {os.path.getsize(OUTPUT_PATH) / 1024 / 1024:.2f} MB")
    except:
        pass
    print()

    # 清理临时文件
    try:
        shutil.rmtree(temp_folder)
        print("临时文件已清理")
    except:
        print("注意: 临时文件夹保留在", temp_folder)

    print()

    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
