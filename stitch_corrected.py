#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
拼接矫正后的隧道图像
"""
import os
import sys
import cv2
import logging
import numpy as np
from pathlib import Path

# 导入拼接模块
from image_stitching import ImageStitcher, StitchingConfig, imread_chinese

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 图像文件夹
IMAGE_FOLDER = r"E:\研究生\毕业相关\大论文\代码\第一步技术选型\图片矫正模块\output\all_corrected\矫正测试2.0"

# 输出路径
OUTPUT_PATH = "./output/panorama_corrected2.0.jpg"

def get_image_files(folder_path):
    """获取文件夹中所有图像文件（按名称排序）"""
    if not os.path.exists(folder_path):
        logger.error(f"文件夹不存在: {folder_path}")
        return None

    image_files = []
    for filename in sorted(os.listdir(folder_path)):
        if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp')):
            image_files.append(os.path.join(folder_path, filename))

    logger.info(f"找到 {len(image_files)} 幅图像")
    return image_files


def resize_images(image_files, max_width=1500, output_dir="./temp_images"):
    """
    缩小图像尺寸以避免内存溢出

    Args:
        image_files: 原始图像路径列表
        max_width: 最大宽度
        output_dir: 输出目录

    Returns:
        缩小后的图像路径列表
    """
    os.makedirs(output_dir, exist_ok=True)
    resized_files = []

    logger.info(f"缩小图像尺寸（最大宽度: {max_width}）...")

    for i, img_path in enumerate(image_files):
        # 读取图像（支持中文路径）
        img = imread_chinese(img_path)
        h, w = img.shape[:2]

        # 计算缩放比例
        if w > max_width:
            scale = max_width / w
            new_w = max_width
            new_h = int(h * scale)
            img_resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
            logger.info(f"  {os.path.basename(img_path)}: {w}x{h} -> {new_w}x{new_h}")
        else:
            img_resized = img
            logger.info(f"  {os.path.basename(img_path)}: {w}x{h} (无需缩放)")

        # 保存缩小后的图像
        output_path = os.path.join(output_dir, f"resized_{i:03d}.jpg")
        cv2.imwrite(output_path, img_resized)
        resized_files.append(output_path)

    logger.info(f"缩小后的图像保存到: {output_dir}")
    return resized_files


def main():
    print("=" * 60)
    print("拼接矫正后的隧道图像")
    print("=" * 60)

    # 获取图像列表
    image_files = get_image_files(IMAGE_FOLDER)
    if not image_files or len(image_files) < 2:
        logger.error("图像数量不足")
        return 1

    for i, f in enumerate(image_files, 1):
        logger.info(f"  {i}. {os.path.basename(f)}")

    print()

    # 缩小图像尺寸以避免内存溢出
    resized_files = resize_images(image_files, max_width=1200)

    # 使用tunnel预设（适合隧道场景），但限制特征点数量避免内存溢出
    logger.info("使用tunnel预设配置...")
    config = StitchingConfig.get_preset('tunnel')
    config.SIFT_N_FEATURES = 3000  # 限制特征点数量，防止内存溢出

    # 创建拼接器
    stitcher = ImageStitcher(config)

    # 执行拼接
    logger.info("开始拼接...")
    result = stitcher.stitch_images(resized_files)

    if result is None:
        logger.error("拼接失败")
        return 1

    # 保存结果
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    cv2.imwrite(OUTPUT_PATH, result)

    h, w = result.shape[:2]
    logger.info(f"拼接成功！")
    logger.info(f"输出: {OUTPUT_PATH}")
    logger.info(f"尺寸: {w} x {h}")

    # 显示结果
    display_img = result.copy()
    if w > 1920:
        scale = 1920 / w
        display_img = cv2.resize(display_img, (1920, int(h * scale)))

    cv2.imshow("拼接结果 - 按任意键关闭", display_img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()

    return 0


if __name__ == "__main__":
    sys.exit(main())
