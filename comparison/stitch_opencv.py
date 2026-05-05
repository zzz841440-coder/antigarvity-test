#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
使用OpenCV内置Stitcher类进行拼接 - 按文件名顺序
"""

import os
import re
import sys
import cv2
import numpy as np


# ============================================================
# 配置
# ============================================================

INPUT_UPPER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\上段"
INPUT_LOWER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\下段"
OUTPUT_DIR = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\output"


# ============================================================
# 辅助函数
# ============================================================

def imread_chinese(path: str) -> np.ndarray:
    """读取中文路径图片"""
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def load_sorted_images(input_folder: str) -> list:
    """加载排序后的图片 - 按文件名数字顺序"""
    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}
    image_files = []

    for filename in os.listdir(input_folder):
        ext = os.path.splitext(filename)[1].lower()
        if ext in image_extensions:
            full_path = os.path.join(input_folder, filename)
            # 提取文件名中的数字作为排序依据
            name_without_ext = os.path.splitext(filename)[0]
            # 尝试提取数字
            match = re.search(r'\d+', name_without_ext)
            if match:
                index = int(match.group())
            else:
                index = 999999
            image_files.append((index, full_path, filename))

    # 按数字顺序排序
    image_files.sort(key=lambda x: x[0])

    images = []
    print(f"  加载 {len(image_files)} 幅图像（按文件名顺序）:")
    for i, (index, path, filename) in enumerate(image_files, 1):
        img = imread_chinese(path)
        if img is not None:
            images.append(img)
            print(f"    {i}. {filename}")

    return images


def stitch_with_opencv(images: list) -> np.ndarray:
    """使用OpenCV Stitcher拼接"""
    stitcher = cv2.Stitcher.create()
    stitcher.setRegistrationResol(0.6)
    stitcher.setSeamEstimationResol(0.1)
    stitcher.setCompositingResol(-1)

    status, pano = stitcher.stitch(images)

    if status == cv2.Stitcher_OK:
        return pano
    else:
        error_messages = {
            cv2.Stitcher_ERR_NEED_MORE_IMGS: "需要更多图片",
            cv2.Stitcher_ERR_HOMOGRAPHY_EST_FAIL: "单应性矩阵估计失败",
            cv2.Stitcher_ERR_CAMERA_PARAMS_ADJUST_FAIL: "相机参数调整失败",
        }
        print(f"  拼接失败: {error_messages.get(status, status)}")
        return None


def save_result(image: np.ndarray, output_path: str):
    """保存结果"""
    cv2.imencode('.jpg', image)[1].tofile(output_path)


def process_folder(input_folder: str, output_name: str, folder_label: str) -> bool:
    """处理单个文件夹"""
    print(f"\n{'='*60}")
    print(f"处理: {folder_label}")
    print(f"{'='*60}")

    images = load_sorted_images(input_folder)

    if len(images) < 2:
        print(f"  错误: 至少需要2幅图像")
        return False

    print(f"\n  开始拼接...")
    result = stitch_with_opencv(images)

    if result is None:
        return False

    # 裁剪黑边
    gray = cv2.cvtColor(result, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 1, 255, cv2.THRESH_BINARY)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if contours:
        x, y, w, h = cv2.boundingRect(contours[0])
        result = result[y:y+h, x:x+w]

    # 保存结果
    output_path = os.path.join(OUTPUT_DIR, output_name)
    save_result(result, output_path)

    h, w = result.shape[:2]
    print(f"\n  拼接成功！")
    print(f"  尺寸: {w} x {h}")
    print(f"  输出: {output_path}")

    return True


# ============================================================
# 主程序
# ============================================================

def main():
    print("="*60)
    print("OpenCV全景拼接 - 正确顺序")
    print("="*60)

    results = {}

    # 处理上段
    success = process_folder(INPUT_UPPER, "upper_panorama_final.jpg", "上段")
    results["上段"] = "成功" if success else "失败"

    # 处理下段
    success = process_folder(INPUT_LOWER, "lower_panorama_final.jpg", "下段")
    results["下段"] = "成功" if success else "失败"

    print("\n" + "="*60)
    print("处理完成")
    print("="*60)
    for name, status in results.items():
        print(f"  {name}: {status}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
