#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
圆柱形投影拼接 - 专为隧道场景设计

隧道是圆柱形场景，直接使用平面单应性变换会导致畸变。
解决方案：
1. 先将每张图片进行圆柱形投影
2. 然后在投影后的图片上进行特征匹配和拼接
3. 这样可以消除透视畸变，避免箭头等关键特征的重影
"""

import os
import re
import sys
import cv2
import logging
import shutil
import numpy as np
from pathlib import Path


# ============================================================
# 配置区域
# ============================================================

INPUT_UPPER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\上段"
INPUT_LOWER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\下段"

OUTPUT_DIR = r"C:\temp_cylindrical_output"
FINAL_OUTPUT_DIR = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\output"

TEMP_IMAGE_FOLDER = r"C:\temp_cylindrical_images"


# ============================================================
# 圆柱形投影实现
# ============================================================

def cylindrical_projection(image: np.ndarray, focal_length: float = None) -> np.ndarray:
    """
    将图像投影到圆柱面上

    原理：将平面图像转换为圆柱形投影，消除透视畸变
    这对于隧道、走廊等圆柱形场景非常重要

    Args:
        image: 输入图像
        focal_length: 焦距，如果为None则自动估算

    Returns:
        圆柱形投影后的图像
    """
    h, w = image.shape[:2]

    # 估算焦距（基于图像宽度）
    if focal_length is None:
        focal_length = w  # 简化假设：焦距等于图像宽度

    # 创建输出图像
    # 圆柱形投影会改变图像尺寸
    # 宽度保持不变，高度可能略有减少
    result_width = w
    result_height = h

    # 创建坐标网格
    x = np.linspace(-w/2, w/2, result_width)
    y = np.linspace(-h/2, h/2, result_height)
    xv, yv = np.meshgrid(x, y)

    # 圆柱形投影公式
    # x' = f * atan(x / f)
    # y' = f * y / sqrt(x^2 + f^2)

    # 计算对应的源图像坐标
    theta = xv / focal_length
    x_src = focal_length * np.tan(theta) + w/2

    h_factor = np.sqrt(xv**2 + focal_length**2) / focal_length
    y_src = yv * h_factor + h/2

    # 边界处理：只映射有效区域
    valid_mask = (x_src >= 0) & (x_src < w) & (y_src >= 0) & (y_src < h)

    # 执行重映射
    map_x = x_src.astype(np.float32)
    map_y = y_src.astype(np.float32)

    # 使用双线性插值
    result = cv2.remap(image, map_x, map_y, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))

    # 创建有效区域掩码
    valid_mask = valid_mask.astype(np.uint8) * 255
    valid_mask_3ch = cv2.merge([valid_mask] * 3)

    # 将无效区域设为黑色
    result = cv2.bitwise_and(result, valid_mask_3ch)

    return result


def auto_estimate_focal(images: list) -> float:
    """
    自动估算焦距

    通过特征匹配和几何关系估算焦距
    """
    # 简化方法：使用图像宽度作为焦距估计
    # 对于FOV约为60度的相机，焦距 ≈ 图像宽度 / (2 * tan(FOV/2))
    if len(images) > 0:
        h, w = images[0].shape[:2]
        # 假设水平FOV约为50-60度
        fov_degrees = 55
        focal_length = w / (2 * np.tan(np.radians(fov_degrees / 2)))
        return focal_length
    return 1000


# ============================================================
# 特征检测与匹配
# ============================================================

def detect_and_match(img1: np.ndarray, img2: np.ndarray,
                     match_ratio: float = 0.7) -> tuple:
    """
    检测和匹配特征点
    """
    # 转灰度
    gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY) if len(img1.shape) == 3 else img1
    gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY) if len(img2.shape) == 3 else img2

    # SIFT检测
    sift = cv2.SIFT_create(nfeatures=5000)
    kp1, desc1 = sift.detectAndCompute(gray1, None)
    kp2, desc2 = sift.detectAndCompute(gray2, None)

    if desc1 is None or desc2 is None:
        return None, None, None

    # FLANN匹配
    FLANN_INDEX_KDTREE = 1
    index_params = dict(algorithm=FLANN_INDEX_KDTREE, trees=5)
    search_params = dict(checks=50)
    flann = cv2.FlannBasedMatcher(index_params, search_params)
    matches = flann.knnMatch(desc1, desc2, k=2)

    # Lowe's ratio test
    good_matches = []
    for m, n in matches:
        if m.distance < match_ratio * n.distance:
            good_matches.append(m)

    return kp1, kp2, good_matches


def compute_homography_ransac(kp1, kp2, matches,
                              reproj_threshold=3.0,
                              max_iters=10000) -> tuple:
    """
    使用RANSAC计算单应性矩阵
    """
    if len(matches) < 10:
        return None, None

    src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)

    H, mask = cv2.findHomography(
        src_pts, dst_pts,
        cv2.RANSAC,
        ransacReprojThreshold=reproj_threshold,
        maxIters=max_iters,
        confidence=0.9995
    )

    return H, mask


# ============================================================
# 图像融合
# ============================================================

def blend_images_cylindrical(img1_warped: np.ndarray,
                             img2_warped: np.ndarray,
                             overlap_width: int = 100) -> np.ndarray:
    """
    融合两幅图像（针对圆柱形投影优化）
    """
    h1, w1 = img1_warped.shape[:2]
    h2, w2 = img2_warped.shape[:2]

    # 计算输出图像尺寸
    output_width = w1 + w2 - overlap_width
    output_height = max(h1, h2)

    result = np.zeros((output_height, output_width, 3), dtype=np.uint8)

    # 将img1放在左侧
    result[:h1, :w1] = img1_warped

    # 计算重叠区域的融合权重
    # 使用渐变权重避免接缝
    for x in range(overlap_width):
        alpha = x / overlap_width  # 从0到1的渐变
        inv_alpha = 1 - alpha

        # 融合重叠区域
        region_x = w1 - overlap_width + x

        if region_x < w1 and x < w2:
            for c in range(3):
                result[:min(h1, h2), region_x, c] = (
                    inv_alpha * img1_warped[:min(h1, h2), region_x, c].astype(float) +
                    alpha * img2_warped[:min(h1, h2), x, c].astype(float)
                ).astype(np.uint8)

    # 将img2的非重叠部分复制到结果
    result[:h2, w1:] = img2_warped[:h2, :w2-overlap_width]

    return result


def stitch_pair_cylindrical(img1: np.ndarray, img2: np.ndarray,
                           focal_length: float) -> np.ndarray:
    """
    使用圆柱形投影拼接两幅图像
    """
    logger = logging.getLogger(__name__)

    # 步骤1：圆柱形投影
    logger.info("应用圆柱形投影...")
    img1_cyl = cylindrical_projection(img1, focal_length)
    img2_cyl = cylindrical_projection(img2, focal_length)

    # 步骤2：特征检测与匹配
    logger.info("特征检测与匹配...")
    kp1, kp2, matches = detect_and_match(img1_cyl, img2_cyl, match_ratio=0.65)

    if matches is None or len(matches) < 10:
        logger.error("匹配点不足")
        return None

    logger.info(f"找到 {len(matches)} 个匹配点")

    # 步骤3：计算单应性矩阵
    logger.info("计算变换矩阵...")
    H, mask = compute_homography_ransac(kp1, kp2, matches)

    if H is None:
        logger.error("无法计算单应性矩阵")
        return None

    inliers = sum(mask)[0]
    logger.info(f"内点数: {inliers}/{len(matches)} ({inliers/len(matches)*100:.1f}%)")

    # 步骤4：图像变换
    h1, w1 = img1_cyl.shape[:2]
    h2, w2 = img2_cyl.shape[:2]

    # 计算变换后的图像尺寸
    corners1 = np.float32([[0, 0], [0, h1], [w1, h1], [w1, 0]]).reshape(-1, 1, 2)
    corners2 = np.float32([[0, 0], [0, h2], [w2, h2], [w2, 0]]).reshape(-1, 1, 2)
    corners2_transformed = cv2.perspectiveTransform(corners2, H)

    all_corners = np.concatenate((corners1, corners2_transformed), axis=0)
    [x_min, y_min] = np.int32(all_corners.min(axis=0).ravel() - 0.5)
    [x_max, y_max] = np.int32(all_corners.max(axis=0).ravel() + 0.5)

    # 平移矩阵
    translation = np.array([[1, 0, -x_min],
                           [0, 1, -y_min],
                           [0, 0, 1]], dtype=np.float64)

    output_size = (x_max - x_min, y_max - y_min)

    # 变换img2
    img2_warped = cv2.warpPerspective(
        img2_cyl, translation.dot(H), output_size,
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT
    )

    # 变换img1（只平移）
    img1_warped = cv2.warpPerspective(
        img1_cyl, translation, output_size,
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT
    )

    # 步骤5：图像融合
    logger.info("图像融合...")
    result = blend_images_cylindrical(img1_warped, img2_warped)

    return result


# ============================================================
# 辅助函数
# ============================================================

def imread_chinese(path: str, max_size: int = 1200) -> np.ndarray:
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


def load_sorted_images(input_folder: str) -> list:
    """加载并排序图片"""
    if not os.path.exists(input_folder):
        return []

    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}
    image_files = []

    for filename in os.listdir(input_folder):
        ext = os.path.splitext(filename)[1].lower()
        if ext in image_extensions:
            full_path = os.path.join(input_folder, filename)
            index = parse_wechat_filename(filename)
            image_files.append((index, full_path, filename))

    image_files.sort(key=lambda x: x[0])

    images = []
    print(f"  加载 {len(image_files)} 幅图像:")
    for i, (index, src_path, filename) in enumerate(image_files, 1):
        img = imread_chinese(src_path)
        if img is not None:
            images.append((img, filename))
            print(f"    {i}. 序号={index} -> {filename}")

    return images


def crop_black_border(image: np.ndarray, threshold: int = 10) -> np.ndarray:
    """裁剪黑边"""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
    _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY)

    non_zero_coords = cv2.findNonZero(binary)
    if non_zero_coords is None:
        return image

    x, y, w, h = cv2.boundingRect(non_zero_coords)
    return image[y:y+h, x:x+w]


def stitch_folder_cylindrical(input_folder: str, output_name: str) -> bool:
    """使用圆柱形投影拼接文件夹中的图片"""
    print(f"\n{'='*60}")
    print(f"处理: {output_name}（圆柱形投影版）")
    print(f"{'='*60}")

    # 加载图片
    images = load_sorted_images(input_folder)

    if len(images) < 2:
        print(f"  错误: 至少需要2幅图像")
        return False

    # 估算焦距
    image_arrays = [img for img, _ in images]
    focal_length = auto_estimate_focal(image_arrays)
    print(f"  估算焦距: {focal_length:.1f} 像素")

    # 依次拼接
    result = image_arrays[0]

    for i in range(1, len(image_arrays)):
        print(f"\n  拼接第 {i+1}/{len(image_arrays)} 幅图像...")
        result = stitch_pair_cylindrical(result, image_arrays[i], focal_length)

        if result is None:
            print(f"  拼接失败")
            return False

    # 裁剪黑边
    result = crop_black_border(result)

    # 保存结果
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    temp_output = os.path.join(OUTPUT_DIR, output_name)
    cv2.imwrite(temp_output, result)

    height, width = result.shape[:2]
    print(f"\n  拼接成功！")
    print(f"  尺寸: {width} x {height}")

    # 复制到最终输出位置
    try:
        os.makedirs(FINAL_OUTPUT_DIR, exist_ok=True)
    except:
        pass

    final_path = os.path.join(FINAL_OUTPUT_DIR, output_name)
    cv2.imencode('.jpg', result)[1].tofile(final_path)
    print(f"  最终输出: {final_path}")

    return True


# ============================================================
# 主程序
# ============================================================

def main():
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s'
    )

    print("="*70)
    print("圆柱形投影拼接系统 - 专为隧道场景设计")
    print("="*70)
    print()
    print("解决原理：")
    print("  隧道是圆柱形场景，平面单应性变换会导致畸变")
    print("  本算法先将图片投影到圆柱面，消除透视畸变")
    print("  然后进行特征匹配和拼接，避免箭头等特征重影")
    print()

    results = {}

    # 处理上段
    success = stitch_folder_cylindrical(INPUT_UPPER, "upper_panorama_cylindrical.jpg")
    results["上段（圆柱形投影）"] = "成功" if success else "失败"

    # 处理下段
    success = stitch_folder_cylindrical(INPUT_LOWER, "lower_panorama_cylindrical.jpg")
    results["下段（圆柱形投影）"] = "成功" if success else "失败"

    # 输出结果
    print("\n" + "="*70)
    print("处理完成！")
    print("="*70)
    for name, status in results.items():
        print(f"  {name}: {status}")

    print(f"\n输出目录: {FINAL_OUTPUT_DIR}")
    print("  - upper_panorama_cylindrical.jpg")
    print("  - lower_panorama_cylindrical.jpg")

    # 清理临时文件
    try:
        shutil.rmtree(OUTPUT_DIR)
    except:
        pass

    return 0 if all(v == "成功" for v in results.values()) else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
