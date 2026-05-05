#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
可视化特征点匹配关系 - 分别展示上段和下段的特征点对应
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

# 输出路径
OUTPUT_DIR = r"C:\temp_matches_output"
FINAL_OUTPUT_DIR = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\output"

# 临时图片文件夹
TEMP_IMAGE_FOLDER = r"C:\temp_viz_images"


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


def load_sorted_images(input_folder: str, temp_folder: str) -> list:
    """加载并排序图片"""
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

    images = []
    print(f"  加载 {len(image_files)} 幅图像:")
    for i, (index, src_path, filename) in enumerate(image_files, 1):
        img = imread_chinese(src_path)
        if img is not None:
            images.append((img, filename))
            print(f"    {i}. 序号={index} -> {filename}")

    return images


def visualize_matches_for_folder(images: list, folder_name: str) -> list:
    """为文件夹中的所有相邻图片对生成特征点匹配可视化"""
    print(f"\n{'='*60}")
    print(f"处理: {folder_name}")
    print(f"{'='*60}")

    if len(images) < 2:
        print(f"  错误: 至少需要2幅图像")
        return []

    # 创建拼接器用于特征检测
    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 5000
    stitcher = ImageStitcher(config)

    match_visualizations = []

    # 为每对相邻图片生成可视化
    for i in range(len(images) - 1):
        img1, name1 = images[i]
        img2, name2 = images[i + 1]

        print(f"\n  匹配图片 {i+1} 和 {i+2}:")
        print(f"    {name1} <-> {name2}")

        # 使用stitcher的可视化方法
        viz = stitcher.visualize_matches(img1, img2, max_matches=200)

        if viz is not None:
            # 添加标签到可视化图像
            h, w = viz.shape[:2]

            # 在图片上添加文字说明
            cv2.putText(viz, f"Match {i+1}-{i+2}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

            match_visualizations.append((viz, f"match_{i+1}_{i+2}"))
            print(f"    特征点匹配可视化成功")
        else:
            print(f"    警告: 无法生成匹配可视化")

    return match_visualizations


def create_combined_visualization(images: list, folder_name: str) -> np.ndarray:
    """创建所有图片拼接的完整可视化（带所有匹配线）"""
    print(f"\n  创建完整拼接可视化...")

    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 5000
    stitcher = ImageStitcher(config)

    # 先拼接所有图片
    image_arrays = [img for img, _ in images]
    result = stitcher.stitch_pair(image_arrays[0], image_arrays[1])

    if result is None:
        return None

    # 继续拼接剩余图片
    for i in range(2, len(image_arrays)):
        result = stitcher.stitch_pair(result, image_arrays[i])
        if result is None:
            return None

    # 调整大小以便显示
    h, w = result.shape[:2]
    max_width = 2000
    if w > max_width:
        scale = max_width / w
        result = cv2.resize(result, (max_width, int(h * scale)))

    # 添加标题
    result_with_title = result.copy()
    cv2.putText(result_with_title, f"{folder_name} - Complete Panorama",
               (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3)

    return result_with_title


def save_visualizations(visualizations: list, combined: np.ndarray,
                        folder_name: str, output_subdir: str):
    """保存可视化结果"""
    # 创建输出子目录
    os.makedirs(output_subdir, exist_ok=True)

    print(f"\n  保存可视化结果:")

    # 保存每对匹配的可视化
    for viz, name in visualizations:
        temp_path = os.path.join(output_subdir, f"{folder_name}_{name}.jpg")
        cv2.imwrite(temp_path, viz)
        print(f"    {name}.jpg")

        # 复制到最终输出位置
        final_name = f"{folder_name}_{name}.jpg"
        final_path = os.path.join(FINAL_OUTPUT_DIR, final_name)
        cv2.imencode('.jpg', viz)[1].tofile(final_path)
        print(f"      -> {final_path}")

    # 保存完整拼接图
    if combined is not None:
        temp_path = os.path.join(output_subdir, f"{folder_name}_panorama.jpg")
        cv2.imwrite(temp_path, combined)
        print(f"    panorama.jpg (完整拼接图)")

        # 复制到最终输出位置
        final_path = os.path.join(FINAL_OUTPUT_DIR, f"{folder_name}_panorama_viz.jpg")
        cv2.imencode('.jpg', combined)[1].tofile(final_path)
        print(f"      -> {final_path}")


def process_folder(input_folder: str, folder_name: str):
    """处理单个文件夹"""
    print(f"\n{'='*70}")
    print(f"处理: {folder_name}")
    print(f"{'='*70}")

    # 清理并创建临时文件夹
    if os.path.exists(TEMP_IMAGE_FOLDER):
        shutil.rmtree(TEMP_IMAGE_FOLDER)
    os.makedirs(TEMP_IMAGE_FOLDER, exist_ok=True)

    # 加载图片
    images = load_sorted_images(input_folder, TEMP_IMAGE_FOLDER)

    if len(images) < 2:
        print(f"  错误: 至少需要2幅图像")
        return False

    # 生成特征点匹配可视化
    visualizations = visualize_matches_for_folder(images, folder_name)

    # 创建完整拼接可视化
    combined = create_combined_visualization(images, folder_name)

    # 保存结果
    output_subdir = os.path.join(OUTPUT_DIR, folder_name)
    save_visualizations(visualizations, combined, folder_name, output_subdir)

    # 清理临时文件
    try:
        shutil.rmtree(TEMP_IMAGE_FOLDER)
    except:
        pass

    print(f"\n  {folder_name} 处理完成！")
    return True


# ============================================================
# 主程序
# ============================================================

def main():
    # 设置日志
    logging.basicConfig(
        level=logging.WARNING,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    print("="*70)
    print("特征点匹配可视化系统")
    print("="*70)

    results = {}

    # 处理上段
    success = process_folder(INPUT_UPPER, "upper")
    results["上段"] = "成功" if success else "失败"

    # 处理下段
    success = process_folder(INPUT_LOWER, "lower")
    results["下段"] = "成功" if success else "失败"

    # 输出结果总结
    print("\n" + "="*70)
    print("处理完成！")
    print("="*70)
    for name, status in results.items():
        print(f"  {name}: {status}")

    print(f"\n输出目录: {FINAL_OUTPUT_DIR}")
    print("  上段可视化:")
    print("    - upper_match_1_2.jpg  (图片1-2匹配)")
    print("    - upper_match_2_3.jpg  (图片2-3匹配)")
    print("    - upper_match_3_4.jpg  (图片3-4匹配)")
    print("    - upper_panorama_viz.jpg (完整拼接图)")
    print("  下段可视化:")
    print("    - lower_match_1_2.jpg  (图片1-2匹配)")
    print("    - lower_match_2_3.jpg  (图片2-3匹配)")
    print("    - lower_match_3_4.jpg  (图片3-4匹配)")
    print("    - lower_panorama_viz.jpg (完整拼接图)")

    # 清理临时输出文件夹
    try:
        shutil.rmtree(OUTPUT_DIR)
    except:
        pass

    return 0 if all(v == "成功" for v in results.values()) else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
