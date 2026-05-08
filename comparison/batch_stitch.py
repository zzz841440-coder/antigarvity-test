#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
批量拼接隧道图片 - 分别处理上段和下段
"""

import os
import re
import sys
import cv2
import logging
import shutil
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
INPUT_UPPER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\上段"
INPUT_LOWER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\下段"

# 输出路径（使用临时不含中文路径，然后复制到目标位置）
OUTPUT_DIR = r"C:\temp_stitch_output"
FINAL_OUTPUT_DIR = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\output"

# 临时图片文件夹
TEMP_IMAGE_FOLDER = r"C:\temp_stitch_images"


# ============================================================
# 辅助函数
# ============================================================

def imread_chinese(path: str, max_size: int = 1024) -> np.ndarray:
    """读取包含中文路径的图片"""
    img_array = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
    if img_array is not None:
        h, w = img_array.shape[:2]
        if max(h, w) > max_size:
            scale = max_size / max(h, w)
            new_w = int(w * scale)
            new_h = int(h * scale)
            img_array = cv2.resize(img_array, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return img_array


def parse_wechat_filename(filename: str) -> int:
    """解析微信图片文件名，提取序号"""
    pattern = r'微信图片_(\d{14})_(\d+)_(\d+)\.(jpg|jpeg|png|bmp)'
    match = re.match(pattern, filename, re.IGNORECASE)
    if match:
        return int(match.group(2))
    return 999999


def prepare_images(input_folder: str, temp_folder: str) -> list:
    """准备图片：复制到临时文件夹并排序"""
    if not os.path.exists(input_folder):
        print(f"错误: 文件夹不存在 - {input_folder}")
        return []

    os.makedirs(temp_folder, exist_ok=True)

    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}
    image_files = []

    for filename in os.listdir(input_folder):
        ext = os.path.splitext(filename)[1].lower()
        if ext in image_extensions:
            full_path = os.path.join(input_folder, filename)
            index = parse_wechat_filename(filename)
            image_files.append((index, full_path, filename))

    # 按序号排序
    image_files.sort(key=lambda x: x[0])

    temp_files = []
    print(f"  找到 {len(image_files)} 幅图像:")
    for i, (index, src_path, filename) in enumerate(image_files, 1):
        temp_name = f"{i:03d}.jpg"
        temp_path = os.path.join(temp_folder, temp_name)
        img = imread_chinese(src_path)
        if img is not None:
            cv2.imwrite(temp_path, img)
            temp_files.append(temp_path)
            print(f"    {i}. 序号={index} -> {filename}")
        else:
            print(f"    警告: 无法读取 {filename}")

    return temp_files


def stitch_folder(input_folder: str, output_name: str) -> bool:
    """拼接单个文件夹的图片"""
    print(f"\n{'='*60}")
    print(f"处理: {output_name}")
    print(f"{'='*60}")

    # 清理并创建临时文件夹
    if os.path.exists(TEMP_IMAGE_FOLDER):
        shutil.rmtree(TEMP_IMAGE_FOLDER)
    os.makedirs(TEMP_IMAGE_FOLDER, exist_ok=True)

    # 准备图片
    image_files = prepare_images(input_folder, TEMP_IMAGE_FOLDER)

    if len(image_files) < 2:
        print(f"  错误: 至少需要2幅图像，当前找到 {len(image_files)} 幅")
        return False

    # 创建拼接器
    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 5000
    stitcher = ImageStitcher(config)

    print(f"  开始拼接...")

    # 执行拼接
    try:
        result = stitcher.stitch_images(image_files)
        if result is None:
            print(f"  拼接失败！")
            return False
    except Exception as e:
        print(f"  拼接过程发生错误：{e}")
        import traceback
        traceback.print_exc()
        return False

    # 保存到临时输出位置
    temp_output = os.path.join(OUTPUT_DIR, output_name)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cv2.imwrite(temp_output, result)

    height, width = result.shape[:2]
    print(f"  拼接成功！")
    print(f"  尺寸: {width} x {height}")
    print(f"  临时输出: {temp_output}")

    # 复制到最终输出位置
    copy_to_final_output(temp_output, output_name)

    # 清理临时文件
    try:
        shutil.rmtree(TEMP_IMAGE_FOLDER)
    except:
        pass

    return True


def copy_to_final_output(temp_path: str, filename: str):
    """复制文件到最终输出位置"""
    # 创建最终输出文件夹（如果不存在）
    # 由于中文路径问题，我们使用特殊方法创建文件夹
    final_dir = FINAL_OUTPUT_DIR
    try:
        os.makedirs(final_dir, exist_ok=True)
    except:
        pass

    final_path = os.path.join(final_dir, filename)

    # 使用numpy复制文件
    img = cv2.imread(temp_path)
    if img is not None:
        cv2.imencode('.jpg', img)[1].tofile(final_path)
        print(f"  最终输出: {final_path}")


# ============================================================
# 主程序
# ============================================================

def main():
    # 设置日志
    logging.basicConfig(
        level=logging.WARNING,  # 减少日志输出
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    print("="*70)
    print("隧道衬砌图像拼接系统 - 批量处理")
    print("="*70)

    results = {}

    # 处理上段
    success = stitch_folder(INPUT_UPPER, "upper_panorama.jpg")
    results["上段"] = "成功" if success else "失败"

    # 处理下段
    success = stitch_folder(INPUT_LOWER, "lower_panorama.jpg")
    results["下段"] = "成功" if success else "失败"

    # 输出结果总结
    print("\n" + "="*70)
    print("处理完成！")
    print("="*70)
    for name, status in results.items():
        print(f"  {name}: {status}")

    print(f"\n输出目录: {FINAL_OUTPUT_DIR}")
    print("  - upper_panorama.jpg (上段全景图)")
    print("  - lower_panorama.jpg (下段全景图)")

    # 清理临时输出文件夹
    try:
        shutil.rmtree(OUTPUT_DIR)
    except:
        pass

    return 0 if all(v == "成功" for v in results.values()) else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
