#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
快速开始脚本 - 隧道衬砌图像拼接
===================================

使用方法：
1. 将隧道衬砌图像放入 ./tunnel_images/ 文件夹
2. 运行此脚本：python quick_start.py
3. 结果保存在 ./panorama_result.jpg

论文出处：基于深度学习的隧道衬砌表观裂缝检测与定量评价方法
对应章节：4.3 隧道衬砌图像拼接
"""

import os
import sys
import cv2
import logging
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 导入拼接模块
from image_stitching import ImageStitcher, StitchingConfig, check_data_format

# ============================================================
# 配置区域
# ============================================================

# 图像文件夹
IMAGE_FOLDER = "./tunnel_images/"

# 输出文件路径
OUTPUT_PATH = "./panorama_result.jpg"

# 是否启用调试模式（显示详细信息）
DEBUG_MODE = False

# 参数配置（根据需要调整）
# 使用默认配置即可，如有特殊需求可修改下面的参数

# ============================================================
# 主程序
# ============================================================

def setup_logging(debug=False):
    """配置日志"""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)


def find_images(folder_path):
    """
    查找文件夹中的所有图像文件

    Args:
        folder_path: 图像文件夹路径

    Returns:
        排序后的图像文件路径列表
    """
    if not os.path.exists(folder_path):
        print(f"❌ 错误：文件夹不存在 - {folder_path}")
        print(f"   请创建文件夹并将图像放入其中")
        return None

    # 支持的图像格式
    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif'}

    # 查找图像文件
    image_files = []
    for filename in os.listdir(folder_path):
        ext = os.path.splitext(filename)[1].lower()
        if ext in image_extensions:
            image_files.append(os.path.join(folder_path, filename))

    if len(image_files) == 0:
        print(f"❌ 错误：在 {folder_path} 中未找到图像文件")
        print(f"   支持的格式：{', '.join(image_extensions)}")
        return None

    # 按文件名排序
    image_files.sort()

    return image_files


def validate_images(image_files):
    """
    验证图像文件

    Args:
        image_files: 图像文件路径列表

    Returns:
        True如果所有图像都有效
    """
    logger = logging.getLogger(__name__)

    logger.info(f"验证 {len(image_files)} 幅图像...")

    for i, img_path in enumerate(image_files, 1):
        if not check_data_format(img_path):
            logger.error(f"  ❌ 图像 {i}/{len(image_files)} 验证失败：{img_path}")
            return False
        logger.debug(f"  ✓ 图像 {i}/{len(image_files)}：{os.path.basename(img_path)}")

    logger.info("✅ 所有图像验证通过")
    return True


def main():
    """主函数"""
    # ========================================================
    # 1. 初始化
    # ========================================================

    print("="*70)
    print("隧道衬砌图像拼接系统")
    print("="*70)
    print()

    # 设置日志
    logger = setup_logging(DEBUG_MODE)

    logger.info("系统初始化完成")
    logger.info(f"图像文件夹：{IMAGE_FOLDER}")
    logger.info(f"输出路径：{OUTPUT_PATH}")
    logger.info(f"调试模式：{'开启' if DEBUG_MODE else '关闭'}")
    print()

    # ========================================================
    # 2. 查找图像
    # ========================================================

    logger.info("正在查找图像文件...")
    image_files = find_images(IMAGE_FOLDER)

    if image_files is None:
        print()
        print("="*70)
        print("使用说明：")
        print("="*70)
        print(f"1. 创建文件夹：{IMAGE_FOLDER}")
        print("2. 将隧道衬砌图像放入该文件夹")
        print("3. 确保图像按顺序命名（如：image_001.jpg, image_002.jpg, ...）")
        print("4. 图像之间需要有重叠区域（至少20-30%）")
        print("5. 重新运行此脚本")
        print()
        return 1

    if len(image_files) < 2:
        logger.error(f"至少需要2幅图像进行拼接，当前找到 {len(image_files)} 幅")
        print()
        print("请添加更多图像后重试")
        return 1

    logger.info(f"找到 {len(image_files)} 幅图像：")
    for i, f in enumerate(image_files, 1):
        logger.info(f"  {i}. {os.path.basename(f)}")
    print()

    # ========================================================
    # 3. 验证图像
    # ========================================================

    if not validate_images(image_files):
        logger.error("图像验证失败")
        return 1

    print()

    # ========================================================
    # 4. 创建拼接器
    # ========================================================

    logger.info("初始化拼接器...")

    # 使用默认配置
    config = StitchingConfig()

    # 可以在这里调整参数（根据实际需求）
    # 例如：
    # config.SIFT_N_FEATURES = 2000  # 限制特征点数量
    # config.MATCH_RATIO_THRESHOLD = 0.7  # 更严格的匹配

    stitcher = ImageStitcher(config)

    logger.info("拼接器初始化完成")
    print()

    # ========================================================
    # 5. 执行拼接
    # ========================================================

    logger.info("="*70)
    logger.info("开始拼接...")
    logger.info("="*70)
    print()

    try:
        result = stitcher.stitch_images(image_files)

        if result is None:
            logger.error("拼接失败！")
            print()
            print("可能的原因：")
            print("1. 图像之间重叠区域太小")
            print("2. 图像质量较差（模糊、噪声）")
            print("3. 光照差异过大")
            print()
            print("建议：")
            print("- 检查图像质量")
            print("- 确保有足够的重叠区域")
            print("- 参考USAGE.md调整参数")
            print()
            return 1

    except Exception as e:
        logger.error(f"拼接过程发生错误：{e}")
        import traceback
        traceback.print_exc()
        return 1

    # ========================================================
    # 6. 保存结果
    # ========================================================

    logger.info("="*70)
    logger.info("拼接成功！")
    logger.info("="*70)
    print()

    # 保存结果
    cv2.imwrite(OUTPUT_PATH, result)

    # 输出结果信息
    height, width = result.shape[:2]
    logger.info(f"输出文件：{OUTPUT_PATH}")
    logger.info(f"图像尺寸：{width} x {height}")
    logger.info(f"文件大小：{os.path.getsize(OUTPUT_PATH) / 1024 / 1024:.2f} MB")
    print()

    # 显示结果
    try:
        # 如果图像太大，缩放到合适大小显示
        display_img = result.copy()
        max_display_width = 1920
        if width > max_display_width:
            scale = max_display_width / width
            new_width = max_display_width
            new_height = int(height * scale)
            display_img = cv2.resize(display_img, (new_width, new_height))
            logger.info(f"图像已缩放显示：{new_width} x {new_height}")

        cv2.imshow("拼接结果 - 按任意键关闭", display_img)
        logger.info("显示结果窗口（按任意键关闭）...")
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    except Exception as e:
        logger.warning(f"无法显示结果：{e}")

    print()
    print("="*70)
    print("✅ 完成！")
    print("="*70)
    print()
    print(f"全景图已保存到：{OUTPUT_PATH}")
    print()

    return 0


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
