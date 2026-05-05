#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
改进的隧道图片拼接 - 解决下半部分错位问题

主要改进：
1. 特征点区域限制 - 只使用图像中上部进行匹配
2. 更严格的RANSAC参数
3. 匹配质量过滤
"""

import os
import re
import sys
import cv2
import logging
import shutil
import numpy as np
from pathlib import Path

# 导入拼接模块
from image_stitching import ImageStitcher, StitchingConfig


# ============================================================
# 配置区域
# ============================================================

# 输入图片文件夹
INPUT_UPPER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\上段"
INPUT_LOWER = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\input\北18-3-27\下段"

# 输出路径
OUTPUT_DIR = r"C:\temp_stitch_output"
FINAL_OUTPUT_DIR = r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\output"

# 临时图片文件夹
TEMP_IMAGE_FOLDER = r"C:\temp_stitch_images"

# 改进参数配置
USE_TOP_REGION_ONLY = True  # 只使用图像上半部分进行特征匹配
TOP_REGION_RATIO = 0.75     # 使用图像上75%区域（排除底部重复纹理）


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

    return temp_files


# ============================================================
# 改进的拼接器
# ============================================================

class ImprovedImageStitcher(ImageStitcher):
    """改进的图像拼接器 - 针对隧道场景优化"""

    def __init__(self, config=None):
        super().__init__(config)

    def detect_and_compute_region(self, image: np.ndarray, top_ratio: float = 0.75):
        """
        只在图像指定区域（通常是上半部分）检测特征点
        这样可以避免底部重复纹理导致的误匹配
        """
        h, w = image.shape[:2]

        # 创建区域掩码
        mask = np.zeros((h, w), dtype=np.uint8)
        region_height = int(h * top_ratio)
        mask[:region_height, :] = 255

        # 在指定区域检测特征点
        keypoints, descriptors = self.detector.sift.detectAndCompute(image, mask)

        logger = logging.getLogger(__name__)
        logger.info(f"在图像上{top_ratio*100:.0f}%区域检测到 {len(keypoints)} 个特征点")

        return keypoints, descriptors

    def stitch_pair_improved(self, img1: np.ndarray, img2: np.ndarray,
                            top_ratio: float = 0.75) -> np.ndarray:
        """
        改进的两图拼接方法
        """
        logger = logging.getLogger(__name__)
        logger.info("-"*60)
        logger.info("开始拼接两幅图像（改进版）")

        # 转换为灰度图
        if len(img1.shape) == 3:
            gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        else:
            gray1 = img1

        if len(img2.shape) == 3:
            gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        else:
            gray2 = img2

        # Step 1: 只在图像上半部分检测特征点
        logger.info(f"Step 1/4: 特征点检测（仅上{top_ratio*100:.0f}%区域）")
        kp1, desc1 = self.detect_and_compute_region(gray1, top_ratio)
        kp2, desc2 = self.detect_and_compute_region(gray2, top_ratio)

        if desc1 is None or desc2 is None:
            logger.error("特征描述符提取失败")
            return None

        # Step 2: 特征匹配（使用更严格的阈值）
        logger.info("Step 2/4: 特征匹配")
        matches = self.matcher.match_features(desc1, desc2)

        min_match_count = self.config.MIN_MATCH_COUNT
        if len(matches) < min_match_count:
            logger.error(f"匹配点数量不足: {len(matches)} < {min_match_count}")
            return None

        # Step 3: 计算单应性矩阵（使用更严格的RANSAC参数）
        logger.info("Step 3/4: 计算单应性矩阵（改进的RANSAC参数）")

        # 提取匹配点坐标
        src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)

        # 使用更严格的RANSAC参数
        H, mask = cv2.findHomography(
            src_pts,
            dst_pts,
            cv2.RANSAC,
            ransacReprojThreshold=2.0,  # 更严格：从5.0降到2.0
            maxIters=8000,              # 更多迭代
            confidence=0.9995           # 更高置信度
        )

        if H is None:
            logger.error("单应性矩阵计算失败")
            return None

        inliers = sum(mask)[0]
        inlier_ratio = inliers / len(matches) * 100

        logger.info(f"单应性矩阵计算成功")
        logger.info(f"  内点数量: {inliers}/{len(matches)} ({inlier_ratio:.1f}%)")

        # 额外检查：如果内点比例太低，说明匹配质量不好
        if inlier_ratio < 15:  # 内点比例至少要15%
            logger.warning(f"内点比例过低 ({inlier_ratio:.1f}%)，可能存在错位")

        # Step 4: 图像变换与融合
        logger.info("Step 4/4: 图像变换与融合")

        # 导入必要的函数
        from image_stitching import warp_and_blend

        panorama = warp_and_blend(img1, img2, H, self.config)

        if panorama is None:
            logger.error("图像变换与融合失败")
            return None

        logger.info(f"拼接完成！输出尺寸: {panorama.shape}")
        return panorama


def stitch_folder_improved(input_folder: str, output_name: str,
                           use_top_only: bool = True) -> bool:
    """使用改进方法拼接单个文件夹的图片"""
    print(f"\n{'='*60}")
    print(f"处理: {output_name}（改进版）")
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

    # 创建改进的拼接器
    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 5000
    # 更严格的匹配参数
    config.MATCH_RATIO_THRESHOLD = 0.55  # 从0.6降到0.55，更严格
    config.MIN_MATCH_COUNT = 30          # 提高最小匹配点数

    stitcher = ImprovedImageStitcher(config)

    print(f"  开始拼接（使用改进算法）...")

    # 执行拼接
    try:
        # 加载图像
        from image_stitching import load_images
        images = load_images(image_files, config)

        if len(images) < 2:
            print(f"  错误: 成功加载的图像数量不足")
            return False

        # 依次拼接
        result = images[0]
        top_ratio = TOP_REGION_RATIO if use_top_only else 1.0

        for i in range(1, len(images)):
            print(f"\n  拼接第 {i+1}/{len(images)} 幅图像...")
            result = stitcher.stitch_pair_improved(result, images[i], top_ratio)

            if result is None:
                print(f"  拼接失败（图像 {i} 和 {i+1}）")
                return False

        # 裁剪黑边
        from image_stitching import crop_black_border
        result = crop_black_border(result, config)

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
    print(f"\n  拼接成功！")
    print(f"  尺寸: {width} x {height}")
    print(f"  临时输出: {temp_output}")

    # 复制到最终输出位置
    final_dir = FINAL_OUTPUT_DIR
    try:
        os.makedirs(final_dir, exist_ok=True)
    except:
        pass

    final_path = os.path.join(final_dir, output_name)
    cv2.imencode('.jpg', result)[1].tofile(final_path)
    print(f"  最终输出: {final_path}")

    # 清理临时文件
    try:
        shutil.rmtree(TEMP_IMAGE_FOLDER)
    except:
        pass

    return True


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
    print("隧道衬砌图像拼接系统 - 改进版（解决下半部分错位）")
    print("="*70)
    print()
    print("改进措施：")
    print("  1. 特征点检测区域限制：仅使用图像上75%区域")
    print("  2. 更严格的匹配阈值：Lowe's ratio = 0.55")
    print("  3. 更严格的RANSAC：重投影阈值 = 2.0，迭代次数 = 8000")
    print()

    results = {}

    # 处理上段
    success = stitch_folder_improved(INPUT_UPPER, "upper_panorama_improved.jpg", USE_TOP_REGION_ONLY)
    results["上段（改进版）"] = "成功" if success else "失败"

    # 处理下段
    success = stitch_folder_improved(INPUT_LOWER, "lower_panorama_improved.jpg", USE_TOP_REGION_ONLY)
    results["下段（改进版）"] = "成功" if success else "失败"

    # 输出结果总结
    print("\n" + "="*70)
    print("处理完成！")
    print("="*70)
    for name, status in results.items():
        print(f"  {name}: {status}")

    print(f"\n输出目录: {FINAL_OUTPUT_DIR}")
    print("  - upper_panorama_improved.jpg (上段改进版)")
    print("  - lower_panorama_improved.jpg (下段改进版)")

    # 清理临时输出文件夹
    try:
        shutil.rmtree(OUTPUT_DIR)
    except:
        pass

    return 0 if all(v == "成功" for v in results.values()) else 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
