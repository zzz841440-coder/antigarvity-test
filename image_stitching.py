"""
隧道衬砌图像拼接算法实现
===================================

论文出处：基于深度学习的隧道衬砌表观裂缝检测与定量评价方法
作者：李锦
对应章节：4.3 隧道衬砌图像拼接
实现日期：2025-01-14

算法简介：
-----------
本模块实现了隧道衬砌图像序列的拼接算法，将多幅具有重叠区域的隧道衬砌图片
拼接成完整的全景图，用于展示裂缝识别结果的连续性。

主要步骤：
1. 图像预处理（去噪、直方图均衡化）
2. 特征点检测与描述（SIFT算法）
3. 特征匹配（FLANN匹配器）
4. 几何变换估计（RANSAC算法计算单应性矩阵）
5. 图像配准与融合（加权融合消除拼接缝隙）
6. 全景图生成与裁剪

外部参考资源：
--------------
[1] OpenCV Image Stitching: https://docs.opencv.org/4.x/d1/d46/group__stitching.html
[2] Image Stitching Tutorial: https://www.geeksforgeeks.org/computer-vision/image-stitching-with-opencv/
[3] Medium - Panorama Stitching: https://medium.com/data-science/image-panorama-stitching-with-opencv-2402bde6b46c
[4] OpenCV Forum Discussion: https://forum.opencv.org/t/perfect-image-stitching/19015
[5] 图像配准实现: https://blog.csdn.net/weixin_38739735/article/details/128783797

实现说明：
-----------
- 采用SIFT特征检测器（论文推荐的特征提取方法）
- 使用FLANN快速近似最近邻匹配器
- RANSAC算法剔除误匹配，提高配准鲁棒性
- 加权融合算法消除拼接缝隙
- 支持多图像顺序拼接
"""

# Standard library
import os
from typing import List, Tuple, Optional, Dict
import logging

# Third-party imports
import numpy as np
import cv2
from pathlib import Path


# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


# ============================================================================
# Configuration Parameters
# ============================================================================

class StitchingConfig:
    """
    图像拼接算法配置参数

    对应论文：4.3节的参数设置
    
    使用方式:
        # 方式1：使用预设
        config = StitchingConfig.get_preset('high_precision')
        
        # 方式2：手动调整
        config = StitchingConfig()
        config.MATCH_RATIO_THRESHOLD = 0.7
    """

    # SIFT特征检测参数
    SIFT_N_FEATURES = 0  # 0表示不限制特征点数量
    SIFT_N_OCTAVE_LAYERS = 3  # 每组 octave 的层数
    SIFT_CONTRAST_THRESHOLD = 0.04  # 对比度阈值，用于过滤弱特征点
    SIFT_EDGE_THRESHOLD = 10  # 边缘阈值，用于消除边缘响应
    SIFT_SIGMA = 1.6  # 高斯核的标准差

    # 特征匹配参数
    MATCH_RATIO_THRESHOLD = 0.75  # Lowe's ratio test，用于筛选优质匹配
    MIN_MATCH_COUNT = 10  # 最小匹配点数量，少于该值认为匹配失败

    # RANSAC参数（论文公式：计算单应性矩阵的鲁棒估计）
    RANSAC_REPROJ_THRESHOLD = 5.0  # 重投影误差阈值（像素）
    RANSAC_MAX_ITERS = 2000  # RANSAC最大迭代次数
    RANSAC_CONFIDENCE = 0.995  # 置信度

    # 图像融合参数
    BLEND_WIDTH = 50  # 融合区域宽度（像素）
    BLEND_ALPHA = 0.5  # 融合权重系数

    # 图像预处理参数
    USE_DENOISING = True  # 是否使用去噪
    DENOISING_STRENGTH = 10  # 去噪强度
    USE_HISTOGRAM_EQUALIZATION = False  # 是否使用直方图均衡化

    # 矫正模块开关
    USE_CORRECTION = False  # 是否在拼接前运行矫正模块1
    CORRECTION_METHOD = "feature"  # 透视矫正方法: "feature" 或 "aruco"
    CORRECTION_OUTPUT_DIR = ""  # 矫正后图片输出目录（空则自动生成临时目录）
    CORRECTION_MAX_WIDTH = 1200  # 矫正后图片缩放最大宽度（矫正产出尺寸很大，需缩小后再拼接）

    # 高级拼接参数（基于 cv2.detail 模块）
    USE_MULTIBAND_BLEND = True  # 多频段融合（Laplacian金字塔，消除色差和接缝）
    MULTIBAND_NUM_BANDS = 4  # 金字塔层数（推荐4，越大越平滑但细节损失越多）
    USE_GRAPH_CUT_SEAM = True  # GraphCut接缝寻找（避免接缝穿过物体）
    USE_BUNDLE_ADJUSTMENT = False  # 全局光束平差（消除顺序拼接累积误差）
    BLEND_MARGIN = 40  # 窄带融合宽度（像素），只在接缝两侧此范围内融合，保留远端细节

    # 全景图裁剪参数
    CROP_BLACK_BORDER = True  # 是否裁剪黑边
    BLACK_THRESHOLD = 10  # 判断黑边的阈值

    @classmethod
    def get_preset(cls, preset_name: str) -> 'StitchingConfig':
        """
        获取预设配置
        
        可用预设:
            - 'default': 默认配置，适合大多数场景
            - 'low_overlap': 图像重叠区域较小（约20-30%重叠）
            - 'high_precision': 高精度对齐，适合解决重影、错位问题
            - 'fast': 快速模式，牺牲精度换速度
            - 'noisy': 图像噪声较大
            - 'tunnel': 隧道/走廊场景专用（纹理重复）
        
        Args:
            preset_name: 预设名称
            
        Returns:
            配置好的 StitchingConfig 实例
        """
        config = cls()
        
        presets = {
            'default': {},  # 使用默认值
            
            'low_overlap': {
                # 放宽匹配条件，适应少量重叠
                'MATCH_RATIO_THRESHOLD': 0.8,
                'MIN_MATCH_COUNT': 8,
                'RANSAC_REPROJ_THRESHOLD': 8.0,
                'RANSAC_MAX_ITERS': 3000,
            },
            
            'high_precision': {
                # 严格匹配，减少错误配对
                'MATCH_RATIO_THRESHOLD': 0.65,
                'RANSAC_REPROJ_THRESHOLD': 3.0,
                'RANSAC_MAX_ITERS': 5000,
                'RANSAC_CONFIDENCE': 0.999,
            },
            
            'fast': {
                # 限制特征点数量，加速处理
                'SIFT_N_FEATURES': 5000,
                'MATCH_RATIO_THRESHOLD': 0.8,
                'RANSAC_MAX_ITERS': 1000,
                'RANSAC_CONFIDENCE': 0.99,
                'USE_DENOISING': False,
                'USE_MULTIBAND_BLEND': False,
                'USE_GRAPH_CUT_SEAM': False,
                'USE_BUNDLE_ADJUSTMENT': False,
            },
            
            'noisy': {
                # 启用去噪，严格筛选匹配点
                'USE_DENOISING': True,
                'DENOISING_STRENGTH': 15,
                'MATCH_RATIO_THRESHOLD': 0.7,
                'RANSAC_REPROJ_THRESHOLD': 3.0,
            },
            
            'tunnel': {
                # 隧道/走廊场景：纹理重复多，需要更严格的匹配
                'MATCH_RATIO_THRESHOLD': 0.6,
                'MIN_MATCH_COUNT': 20,
                'RANSAC_REPROJ_THRESHOLD': 3.0,
                'RANSAC_MAX_ITERS': 5000,
                'RANSAC_CONFIDENCE': 0.999,
                'USE_DENOISING': True,
                'USE_MULTIBAND_BLEND': True,
                'USE_GRAPH_CUT_SEAM': True,
                'USE_BUNDLE_ADJUSTMENT': True,
            },
        }
        
        if preset_name not in presets:
            available = ', '.join(presets.keys())
            raise ValueError(f"未知预设 '{preset_name}'，可用预设: {available}")
        
        # 应用预设参数
        for key, value in presets[preset_name].items():
            setattr(config, key, value)
        
        logger.info(f"使用预设配置: {preset_name}")
        return config
    
    @classmethod
    def list_presets(cls) -> None:
        """打印所有可用预设及其说明"""
        print("=" * 60)
        print("可用配置预设")
        print("=" * 60)
        print("  default       : 默认配置，适合大多数场景")
        print("  low_overlap   : 图像重叠区域较小（约20-30%重叠）")
        print("  high_precision: 高精度对齐，解决重影/错位")
        print("  fast          : 快速模式，牺牲精度换速度")
        print("  noisy         : 图像噪声较大")
        print("  tunnel        : 隧道/走廊场景（纹理重复）")
        print("=" * 60)
        print("使用方式: config = StitchingConfig.get_preset('預設名')")
        print("=" * 60)


# ============================================================================
# Image Preprocessing Module
# ============================================================================

def preprocess_image(image: np.ndarray,
                   config: StitchingConfig = None) -> np.ndarray:
    """
    图像预处理

    对应论文步骤：图像预处理（去噪、增强）

    Args:
        image: 输入图像 (H, W, C) 或 (H, W)
        config: 配置参数

    Returns:
        预处理后的图像
    """
    if config is None:
        config = StitchingConfig()

    # 转换为灰度图（如果是彩色图）
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()

    # 去噪处理（对应论文：去除采集噪声）
    if config.USE_DENOISING:
        # 使用非局部均值去噪，保留边缘信息
        gray = cv2.fastNlMeansDenoising(gray, None,
                                        h=config.DENOISING_STRENGTH,
                                        templateWindowSize=7,
                                        searchWindowSize=21)
        logger.debug("应用非局部均值去噪")

    # 直方图均衡化（可选，增强对比度）
    if config.USE_HISTOGRAM_EQUALIZATION:
        gray = cv2.equalizeHist(gray)
        logger.debug("应用直方图均衡化")

    return gray


def imread_chinese(path: str) -> np.ndarray:
    """
    读取支持中文路径的图像（Windows兼容）

    Args:
        path: 图像文件路径

    Returns:
        图像数组
    """
    img_array = np.fromfile(path, dtype=np.uint8)
    img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
    return img


def load_images(image_paths: List[str],
               config: StitchingConfig = None) -> List[np.ndarray]:
    """
    批量加载图像

    Args:
        image_paths: 图像文件路径列表
        config: 配置参数

    Returns:
        原始彩色图像列表（用于拼接和融合）
    """
    if config is None:
        config = StitchingConfig()

    images = []
    for i, path in enumerate(image_paths):
        # 读取图像（保持彩色）- 支持中文路径
        img = imread_chinese(path)
        if img is None:
            logger.error(f"无法读取图像: {path}")
            continue

        logger.info(f"加载图像 {i+1}/{len(image_paths)}: {path}")
        logger.debug(f"  尺寸: {img.shape[1]}x{img.shape[0]}")

        # 直接保留原始彩色图像，特征检测时会单独转换为灰度图
        images.append(img)

    logger.info(f"成功加载 {len(images)} 幅图像")
    return images


# ============================================================================
# Feature Detection and Matching Module
# ============================================================================

class FeatureDetector:
    """
    特征检测器

    对应论文：特征点检测与描述提取
    使用SIFT算法（Scale-Invariant Feature Transform）
    """

    def __init__(self, config: StitchingConfig = None):
        """
        初始化SIFT检测器

        数学原理：
        SIFT算法在尺度空间中检测极值点，具体步骤：
        1. 构建高斯尺度空间：L(x,y,σ) = G(x,y,σ) * I(x,y)
        2. 检测尺度空间极值点
        3. 精确定位特征点位置
        4. 计算特征点的主方向
        5. 生成特征描述符

        对应论文公式：SIFT特征提取算法
        """
        if config is None:
            config = StitchingConfig()

        self.sift = cv2.SIFT_create(
            nfeatures=config.SIFT_N_FEATURES,
            nOctaveLayers=config.SIFT_N_OCTAVE_LAYERS,
            contrastThreshold=config.SIFT_CONTRAST_THRESHOLD,
            edgeThreshold=config.SIFT_EDGE_THRESHOLD,
            sigma=config.SIFT_SIGMA
        )
        logger.info("SIFT特征检测器初始化完成")

    def detect_and_compute(self, image: np.ndarray) -> Tuple[List, np.ndarray]:
        """
        检测特征点并计算描述符

        Args:
            image: 输入图像（灰度图）

        Returns:
            keypoints: 特征点列表
            descriptors: 特征描述符数组 (N, 128)
                        SIFT描述符是128维向量
        """
        keypoints, descriptors = self.sift.detectAndCompute(image, None)

        logger.info(f"检测到 {len(keypoints)} 个特征点")
        logger.debug(f"描述符形状: {descriptors.shape if descriptors is not None else 'None'}")

        return keypoints, descriptors


class FeatureMatcher:
    """
    特征匹配器

    对应论文：特征匹配与几何验证

    使用FLANN（Fast Library for Approximate Nearest Neighbors）匹配器
    实现快速的最近邻搜索
    """

    def __init__(self, config: StitchingConfig = None):
        """
        初始化FLANN匹配器

        FLANN参数：
        - algorithm: KDTREE（对于SIFT描述符）
        - trees: 构建的KD树数量
        """
        if config is None:
            config = StitchingConfig()

        # FLANN参数配置
        FLANN_INDEX_KDTREE = 1
        index_params = dict(algorithm=FLANN_INDEX_KDTREE, trees=5)
        search_params = dict(checks=50)

        self.flann = cv2.FlannBasedMatcher(index_params, search_params)
        self.config = config
        logger.info("FLANN特征匹配器初始化完成")

    def match_features(self,
                     desc1: np.ndarray,
                     desc2: np.ndarray) -> List[cv2.DMatch]:
        """
        匹配两组特征描述符

        数学原理：
        使用k-近邻搜索（k=2），然后应用Lowe's ratio test：

        ratio = distance(best_match) / distance(second_best_match)

        如果 ratio < threshold，则保留该匹配点

        这是为了排除不正确的匹配点

        Args:
            desc1: 第一组描述符
            desc2: 第二组描述符

        Returns:
            matches: 筛选后的匹配点列表
        """
        if desc1 is None or desc2 is None:
            logger.error("描述符为空，无法匹配")
            return []

        # k=2 表示查找每个点的2个最近邻
        matches = self.flann.knnMatch(desc1, desc2, k=2)

        # Lowe's ratio test
        good_matches = []
        for i, (m, n) in enumerate(matches):
            # 如果第一匹配的距离明显小于第二匹配，则认为是好的匹配
            if m.distance < self.config.MATCH_RATIO_THRESHOLD * n.distance:
                good_matches.append(m)

        logger.info(f"找到 {len(good_matches)} 个优质匹配点 "
                   f"(比例: {len(good_matches)/max(len(matches), 1)*100:.1f}%)")

        return good_matches


# ============================================================================
# Image Registration Module
# ============================================================================

def compute_homography(kp1: List,
                      kp2: List,
                      matches: List[cv2.DMatch],
                      config: StitchingConfig = None) -> Optional[np.ndarray]:
    """
    计算单应性矩阵（Homography Matrix）

    数学原理：
    单应性矩阵 H 描述了两个平面之间的投影变换关系：

    [x']   [h00 h01 h02] [x]
    [y'] = [h10 h11 h12] [y]
    [1 ]   [h20 h21 h22] [1]

    使用RANSAC（Random Sample Consensus）算法鲁棒地估计H：
    1. 随机选择4对匹配点
    2. 计算单应性矩阵H
    3. 计算内点（inliers）数量
    4. 迭代多次，选择内点最多的H

    对应论文：RANSAC算法计算图像变换矩阵

    Args:
        kp1: 第一幅图像的特征点
        kp2: 第二幅图像的特征点
        matches: 匹配点对
        config: 配置参数

    Returns:
        H: 3x3单应性矩阵，如果计算失败返回None
        mask: 内点标记数组
    """
    if config is None:
        config = StitchingConfig()

    if len(matches) < config.MIN_MATCH_COUNT:
        logger.error(f"匹配点数量不足 ({len(matches)} < {config.MIN_MATCH_COUNT})")
        return None

    # 提取匹配点的坐标
    src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
    dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)

    # 使用RANSAC计算单应性矩阵
    # 对应论文：公式(4.x) RANSAC鲁棒估计
    H, mask = cv2.findHomography(
        src_pts,
        dst_pts,
        cv2.RANSAC,
        ransacReprojThreshold=config.RANSAC_REPROJ_THRESHOLD,
        maxIters=config.RANSAC_MAX_ITERS,
        confidence=config.RANSAC_CONFIDENCE
    )

    if H is None:
        logger.error("单应性矩阵计算失败")
        return None

    # 计算内点比例
    inliers = sum(mask)[0]
    inlier_ratio = inliers / len(matches) * 100

    logger.info(f"单应性矩阵计算成功")
    logger.info(f"  内点数量: {inliers}/{len(matches)} ({inlier_ratio:.1f}%)")
    logger.debug(f"  单应性矩阵:\n{H}")

    return H, mask


# ============================================================================
# Image Warping and Blending Module
# ============================================================================

def warp_and_blend(img1: np.ndarray,
                  img2: np.ndarray,
                  H: np.ndarray,
                  config: StitchingConfig = None,
                  return_transforms: bool = False):
    """
    图像配准与融合

    数学原理：
    1. 使用单应性矩阵H对img1进行透视变换
    2. 将变换后的img1与img2进行融合
    3. 在重叠区域使用加权融合消除缝隙

    对应论文：图像变换与融合算法

    Args:
        img1: 第一幅图像（将被变换）
        img2: 第二幅图像（参考图像）
        H: 单应性矩阵（img1 -> img2的变换）
        config: 配置参数

    Returns:
        result: 拼接后的全景图像
    """
    if config is None:
        config = StitchingConfig()

    # 获取图像尺寸
    h1, w1 = img1.shape[:2]
    h2, w2 = img2.shape[:2]

    logger.info(f"图像尺寸: img1={w1}x{h1}, img2={w2}x{h2}")

    # 计算img1变换后的四个角点坐标
    # 对应论文：计算变换后的图像边界
    corners1 = np.float32([[0, 0], [0, h1], [w1, h1], [w1, 0]]).reshape(-1, 1, 2)
    corners2 = np.float32([[0, 0], [0, h2], [w2, h2], [w2, 0]]).reshape(-1, 1, 2)

    # 变换img1的角点
    corners1_transformed = cv2.perspectiveTransform(corners1, H)

    # 合并所有角点，确定输出图像的尺寸
    all_corners = np.concatenate((corners2, corners1_transformed), axis=0)

    # 计算边界
    [x_min, y_min] = np.int32(all_corners.min(axis=0).ravel() - 0.5)
    [x_max, y_max] = np.int32(all_corners.max(axis=0).ravel() + 0.5)

    # 计算平移向量，确保所有图像都在正坐标区域
    translation = np.array([[1, 0, -x_min],
                           [0, 1, -y_min],
                           [0, 0, 1]], dtype=np.float64)

    logger.info(f"输出图像尺寸: {x_max - x_min} x {y_max - y_min}")

    # 应用透视变换和平移
    output_size = (x_max - x_min, y_max - y_min)

    # 安全检查：防止输出图像过大导致内存溢出
    # 如果输出面积超过输入面积和的10倍，或者单边超过30000像素，则认为是异常的单应性矩阵
    input_area = w1 * h1 + w2 * h2
    output_area = output_size[0] * output_size[1]
    
    if output_area > 10 * input_area or output_size[0] > 30000 or output_size[1] > 30000:
        logger.error(f"警告：计算出的输出图像尺寸过大 ({output_size[0]}x{output_size[1]})")
        logger.error("这通常是由于特征匹配错误导致单应性矩阵异常")
        return None

    # 变换img1
    img1_warped = cv2.warpPerspective(
        img1,
        translation.dot(H),
        output_size,
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT
    )

    # 将img2放置在相应位置（只平移，不透视变换）
    img2_warped = cv2.warpPerspective(
        img2,
        translation,
        output_size,
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT
    )

    # 图像融合
    # 高级融合：GraphCut接缝 + 多频段融合（消除色差和重影）
    if config.USE_MULTIBAND_BLEND or config.USE_GRAPH_CUT_SEAM:
        result = seam_find_and_blend(img1_warped, img2_warped, config)
    else:
        # 原有距离加权融合
        result = blend_images(img1_warped, img2_warped, config)

    if return_transforms:
        transforms = {
            'combined_H': translation.dot(H),   # img1 (累积结果) 的完整变换
            'translation_H': translation,        # img2 (新图) 的平移变换
            'output_size': output_size,
        }
        return result, transforms

    return result


def blend_images(img1: np.ndarray,
                img2: np.ndarray,
                config: StitchingConfig = None) -> np.ndarray:
    """
    渐变权重融合两幅图像

    数学原理：
    - 仅img1有效区域：使用img1
    - 仅img2有效区域：使用img2
    - 重叠区域：根据距离边缘的远近进行渐变融合
      result = α * img1 + (1-α) * img2
      其中α是img1区域的距离权重

    Args:
        img1: 第一幅图像（变换后的图像）
        img2: 第二幅图像（参考图像）
        config: 配置参数

    Returns:
        融合后的图像
    """
    if config is None:
        config = StitchingConfig()

    # 创建掩码（标记有效的图像区域）
    if len(img1.shape) == 3:
        mask1 = (img1.sum(axis=2) > 0).astype(np.uint8)
        mask2 = (img2.sum(axis=2) > 0).astype(np.uint8)
    else:
        mask1 = (img1 > 0).astype(np.uint8)
        mask2 = (img2 > 0).astype(np.uint8)

    # 计算各区域
    only_img1 = mask1 & (~mask2)  # 仅img1有效
    only_img2 = mask2 & (~mask1)  # 仅img2有效
    overlap = mask1 & mask2       # 重叠区域

    logger.debug(f"仅img1区域: {only_img1.sum()} 像素")
    logger.debug(f"仅img2区域: {only_img2.sum()} 像素")
    logger.debug(f"重叠区域: {overlap.sum()} 像素")

    # 创建结果图像
    result = np.zeros_like(img1, dtype=np.float32)

    # 1. 仅img1有效区域：使用img1
    if len(img1.shape) == 3:
        for c in range(3):
            result[:, :, c] = np.where(only_img1, img1[:, :, c].astype(np.float32), result[:, :, c])
    else:
        result = np.where(only_img1, img1.astype(np.float32), result)

    # 2. 仅img2有效区域：使用img2
    if len(img2.shape) == 3:
        for c in range(3):
            result[:, :, c] = np.where(only_img2, img2[:, :, c].astype(np.float32), result[:, :, c])
    else:
        result = np.where(only_img2, img2.astype(np.float32), result)

    # 3. 重叠区域：使用渐变权重融合
    if overlap.sum() > 0:
        # 计算距离变换：每个像素到最近黑边的距离
        # 距离越大，权重越高（表示该像素离有效区域中心越近）
        dist1 = cv2.distanceTransform(mask1, cv2.DIST_L2, 5)
        dist2 = cv2.distanceTransform(mask2, cv2.DIST_L2, 5)
        
        # 计算img1的权重：dist1 / (dist1 + dist2)
        # 在重叠区域，距离img1边缘远的点，给img1更高权重
        weight_sum = dist1 + dist2
        # 避免除零
        weight_sum = np.where(weight_sum == 0, 1, weight_sum)
        alpha = dist1 / weight_sum
        
        # 仅在重叠区域应用渐变融合
        if len(img1.shape) == 3:
            for c in range(3):
                blended_channel = (
                    alpha * img1[:, :, c].astype(np.float32) + 
                    (1 - alpha) * img2[:, :, c].astype(np.float32)
                )
                result[:, :, c] = np.where(overlap, blended_channel, result[:, :, c])
        else:
            blended = alpha * img1.astype(np.float32) + (1 - alpha) * img2.astype(np.float32)
            result = np.where(overlap, blended, result)

    result = np.clip(result, 0, 255).astype(np.uint8)
    logger.debug("应用渐变权重融合算法")

    return result


def seam_find_and_blend(img1: np.ndarray,
                        img2: np.ndarray,
                        config: StitchingConfig = None) -> np.ndarray:
    """
    高级融合管线：接缝寻找 + 窄带多频段融合

    解决的问题：
    - 简单距离加权融合产生色差和可见接缝
    - 全图多频段融合在对齐不完美时导致细节模糊

    策略：
    1. DpSeamFinder寻找最优接缝线（避开纹理差异大的区域）
    2. 在接缝线两侧 BLEND_MARGIN 像素内做 MultiBandBlender 融合
    3. 非重叠区域和远离接缝的区域直接取原始像素（保留细节）

    Args:
        img1: 变换后的图像
        img2: 参考图像
        config: 配置参数

    Returns:
        融合后的图像
    """
    if config is None:
        config = StitchingConfig()

    h, w = img1.shape[:2]

    # 1. 构造原始掩码
    if len(img1.shape) == 3:
        raw_mask1 = (img1.sum(axis=2) > 0).astype(np.uint8) * 255
        raw_mask2 = (img2.sum(axis=2) > 0).astype(np.uint8) * 255
    else:
        raw_mask1 = (img1 > 0).astype(np.uint8) * 255
        raw_mask2 = (img2 > 0).astype(np.uint8) * 255

    mask1 = raw_mask1.copy()
    mask2 = raw_mask2.copy()

    # 2. 接缝寻找
    overlap = (raw_mask1 > 0) & (raw_mask2 > 0)
    overlap_pixels = overlap.sum()

    if overlap_pixels < 100:
        # 无有效重叠，直接合成
        logger.debug("重叠区域过小，直接合成")
        return _composite_nonoverlap(img1, img2, raw_mask1, raw_mask2)

    # 用 DpSeamFinder 找最优接缝
    seam_found = False
    if config.USE_GRAPH_CUT_SEAM:
        try:
            seam_finder = cv2.detail_DpSeamFinder('COLOR')
            corners = [(0, 0), (0, 0)]
            updated_masks = seam_finder.find(
                [img1, img2], corners, [raw_mask1, raw_mask2]
            )
            if updated_masks is not None and len(updated_masks) == 2:
                mask1 = updated_masks[0]
                mask2 = updated_masks[1]
                seam_found = True
                logger.info("接缝寻找完成 (DpSeamFinder)")
        except Exception as e:
            logger.warning("接缝寻找失败: %s", e)

    # 3. 窄带融合：只在接缝线附近做 MultiBandBlender
    if config.USE_MULTIBAND_BLEND:
        try:
            # 找到接缝线（两 mask 都有效的区域的边界带）
            # 构造窄带掩码：只在接缝两侧 BLEND_MARGIN 像素内融合
            blend_margin = getattr(config, 'BLEND_MARGIN', 40)

            # 计算到各自 mask 边缘的距离
            binary1 = (mask1 > 0).astype(np.uint8)
            binary2 = (mask2 > 0).astype(np.uint8)

            # dist1: mask1 内部到 mask1 边缘的距离
            dist_to_mask1_edge = cv2.distanceTransform(binary1, cv2.DIST_L2, 5)
            # dist2: mask2 内部到 mask2 边缘的距离
            dist_to_mask2_edge = cv2.distanceTransform(binary2, cv2.DIST_L2, 5)

            # 窄带 = 靠近接缝线的区域（距离各自 mask 边缘 <= blend_margin）
            narrow_band1 = (dist_to_mask1_edge <= blend_margin) & (binary1 > 0)
            narrow_band2 = (dist_to_mask2_edge <= blend_margin) & (binary2 > 0)
            narrow_band = narrow_band1 | narrow_band2

            # 构造窄带 mask（只在窄带内融合，其他地方直接取像素）
            narrow_mask1 = np.where(narrow_band, mask1, np.uint8(0))
            narrow_mask2 = np.where(narrow_band, mask2, np.uint8(0))

            # 先用 MultiBandBlender 在窄带内融合
            blender = cv2.detail_MultiBandBlender()
            blender.setNumBands(config.MULTIBAND_NUM_BANDS)
            blender.prepare((0, 0, w, h))
            blender.feed(img1.astype(np.int16), narrow_mask1, (0, 0))
            blender.feed(img2.astype(np.int16), narrow_mask2, (0, 0))
            blended, _ = blender.blend(None, None)
            blended = np.clip(blended, 0, 255).astype(np.uint8)

            # 合成最终结果：窄带内用融合结果，其他区域用原始像素
            result = np.zeros_like(img1)
            only1 = (raw_mask1 > 0) & (raw_mask2 == 0)
            only2 = (raw_mask2 > 0) & (raw_mask1 == 0)
            band_region = narrow_band & (raw_mask1 > 0) & (raw_mask2 > 0)

            if len(img1.shape) == 3:
                for c in range(3):
                    result[:, :, c] = np.where(only1, img1[:, :, c],
                                        np.where(only2, img2[:, :, c],
                                        np.where(band_region, blended[:, :, c],
                                        np.where(raw_mask1 > 0, img1[:, :, c], img2[:, :, c]))))
            else:
                result = np.where(only1, img1,
                         np.where(only2, img2,
                         np.where(band_region, blended,
                         np.where(raw_mask1 > 0, img1, img2))))

            logger.info("窄带多频段融合完成 (margin=%d, bands=%d)", blend_margin, config.MULTIBAND_NUM_BANDS)
            return result

        except Exception as e:
            logger.warning("多频段融合失败，回退到距离加权: %s", e)

    # Fallback: 使用原有距离加权融合
    return blend_images(img1, img2, config)


def _composite_nonoverlap(img1, mask1, img2, mask2):
    """无重叠区域时直接合成"""
    result = img1.copy()
    only2 = (mask2 > 0) & (mask1 == 0)
    if len(img1.shape) == 3:
        for c in range(3):
            result[:, :, c] = np.where(only2, img2[:, :, c], result[:, :, c])
    else:
        result = np.where(only2, img2, result)
    return result


def crop_black_border(image: np.ndarray,
                     config: StitchingConfig = None) -> np.ndarray:
    """
    裁剪图像的黑边

    Args:
        image: 输入图像
        config: 配置参数

    Returns:
        裁剪后的图像
    """
    if config is None:
        config = StitchingConfig()

    if not config.CROP_BLACK_BORDER:
        return image

    # 转换为灰度图
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()

    # 二值化（黑边为0）
    _, binary = cv2.threshold(gray, config.BLACK_THRESHOLD, 255, cv2.THRESH_BINARY)

    # 方法1：使用所有非零像素的边界框（更可靠）
    non_zero_coords = cv2.findNonZero(binary)
    if non_zero_coords is None:
        logger.warning("未找到有效区域，跳过裁剪")
        return image
    
    x, y, w, h = cv2.boundingRect(non_zero_coords)

    # 裁剪
    cropped = image[y:y+h, x:x+w]

    logger.info(f"裁剪黑边: {image.shape} -> {cropped.shape}")

    return cropped


# ============================================================================
# Main Stitching Pipeline
# ============================================================================

class ImageStitcher:
    """
    图像拼接器

    对应论文：4.3节 隧道衬砌图像拼接完整流程

    使用示例：
        stitcher = ImageStitcher()
        result = stitcher.stitch_images(['image1.jpg', 'image2.jpg', 'image3.jpg'])
        cv2.imwrite('panorama.jpg', result)
    """

    def __init__(self, config: StitchingConfig = None):
        """
        初始化拼接器

        Args:
            config: 配置参数
        """
        self.config = config if config is not None else StitchingConfig()
        self.detector = FeatureDetector(self.config)
        self.matcher = FeatureMatcher(self.config)

        logger.info("="*60)
        logger.info("图像拼接器初始化完成")
        logger.info("="*60)

    def _compute_pair_homography(self,
                                 img1: np.ndarray,
                                 img2: np.ndarray) -> Optional[np.ndarray]:
        """
        仅计算两幅图像的单应性矩阵（不做 warp/blend）
        供 bundle adjustment 预计算阶段使用。
        """
        gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY) if len(img1.shape) == 3 else img1
        gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY) if len(img2.shape) == 3 else img2

        kp1, desc1 = self.detector.detect_and_compute(gray1)
        kp2, desc2 = self.detector.detect_and_compute(gray2)

        if desc1 is None or desc2 is None:
            return None

        matches = self.matcher.match_features(desc1, desc2)
        if len(matches) < self.config.MIN_MATCH_COUNT:
            return None

        result = compute_homography(kp1, kp2, matches, self.config)
        return result[0] if result is not None else None

    def stitch_pair(self,
                   img1: np.ndarray,
                   img2: np.ndarray,
                   return_transforms: bool = False) -> Optional[np.ndarray]:
        """
        拼接两幅图像

        完整流程：
        1. 特征点检测（SIFT）
        2. 特征匹配（FLANN + Lowe's ratio test）
        3. 计算单应性矩阵（RANSAC）
        4. 图像变换与融合

        Args:
            img1: 第一幅图像
            img2: 第二幅图像

        Returns:
            拼接结果，失败返回None
        """
        logger.info("-"*60)
        logger.info("开始拼接两幅图像")

        # 将彩色图像转换为灰度图（用于特征检测）
        if len(img1.shape) == 3:
            gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        else:
            gray1 = img1
        
        if len(img2.shape) == 3:
            gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        else:
            gray2 = img2

        # Step 1: 特征检测（使用灰度图）
        logger.info("Step 1/4: 特征点检测")
        kp1, desc1 = self.detector.detect_and_compute(gray1)
        kp2, desc2 = self.detector.detect_and_compute(gray2)

        if desc1 is None or desc2 is None:
            logger.error("特征描述符提取失败")
            return None

        # Step 2: 特征匹配
        logger.info("Step 2/4: 特征匹配")
        matches = self.matcher.match_features(desc1, desc2)

        if len(matches) < self.config.MIN_MATCH_COUNT:
            logger.error(f"匹配点数量不足: {len(matches)} < {self.config.MIN_MATCH_COUNT}")
            return None

        # Step 3: 计算单应性矩阵
        logger.info("Step 3/4: 计算单应性矩阵")
        result = compute_homography(kp1, kp2, matches, self.config)

        if result is None:
            return None

        H, mask = result

        # Step 4: 图像变换与融合
        logger.info("Step 4/4: 图像变换与融合")
        panorama = warp_and_blend(img1, img2, H, self.config,
                                  return_transforms=return_transforms)

        if return_transforms:
            panorama, transforms = panorama
        else:
            transforms = None

        if panorama is None:
            logger.error("图像变换与融合失败（可能是单应性矩阵异常导致）")
            return None

        # 注意：不在这里裁剪黑边，等所有图像拼接完成后再统一裁剪
        logger.info(f"拼接完成！输出尺寸: {panorama.shape}")

        if return_transforms:
            return panorama, transforms
        return panorama

    def stitch_images(self,
                     image_paths: List[str],
                     seam_visualize: bool = False,
                     seam_output_dir: str = None) -> Optional[np.ndarray]:
        """
        顺序拼接多幅图像

        拼接策略：
        - 假设图像已经按照重叠顺序排列
        - 依次将相邻图像对进行拼接
        - img1 + img2 -> result1
        - result1 + img3 -> result2
        - ...

        Args:
            image_paths: 图像文件路径列表（按顺序）

        Returns:
            最终的全景图像
        """
        if len(image_paths) < 2:
            logger.error("至少需要2幅图像进行拼接")
            return None

        logger.info("="*60)
        logger.info(f"开始拼接 {len(image_paths)} 幅图像")
        logger.info("="*60)

        # ---------- 矫正模块1 开关 ----------
        if self.config.USE_CORRECTION:
            try:
                from correction_module1 import correct_images, check_correction_available
            except ImportError:
                logger.error("矫正模块1导入失败，请确认 correction_module1.py 存在")
                return None

            available, msg = check_correction_available()
            if not available:
                logger.error("矫正模块1不可用: %s", msg)
                return None

            logger.info("[矫正模块1] 开启，正在矫正输入图片...")
            import tempfile
            correction_output = self.config.CORRECTION_OUTPUT_DIR or tempfile.mkdtemp(
                prefix="corrected_"
            )
            corrected_paths = correct_images(
                input_dir=str(Path(image_paths[0]).parent),
                output_dir=correction_output,
                method=self.config.CORRECTION_METHOD,
            )
            if not corrected_paths:
                logger.error("矫正模块1: 所有图片矫正失败")
                return None
            # 按原始顺序重排矫正后路径
            name_to_corrected = {Path(p).name: p for p in corrected_paths}
            image_paths = [
                name_to_corrected.get(Path(p).name, p) for p in image_paths
            ]
            # 过滤掉未矫正成功的
            image_paths = [p for p in image_paths if os.path.exists(p)]

            # 矫正后图片通常尺寸很大，需要缩放后再拼接
            max_w = self.config.CORRECTION_MAX_WIDTH
            if max_w > 0:
                resized_dir = os.path.join(
                    os.path.dirname(image_paths[0]), "_resized"
                )
                os.makedirs(resized_dir, exist_ok=True)
                new_paths = []
                for p in image_paths:
                    img_tmp = imread_chinese(p)
                    if img_tmp is not None and img_tmp.shape[1] > max_w:
                        scale = max_w / img_tmp.shape[1]
                        img_tmp = cv2.resize(
                            img_tmp, (max_w, int(img_tmp.shape[0] * scale)),
                            interpolation=cv2.INTER_AREA
                        )
                    rp = os.path.join(resized_dir, os.path.basename(p))
                    cv2.imwrite(rp, img_tmp)
                    new_paths.append(rp)
                image_paths = new_paths
                logger.info("[矫正模块1] 缩放至最大宽度 %d px", max_w)

            logger.info("[矫正模块1] 矫正完成，继续拼接 %d 张图片", len(image_paths))
            if len(image_paths) < 2:
                logger.error("矫正后可用图片不足2张")
                return None
        # ---------- 矫正模块1 开关结束 ----------

        # 加载所有图像
        images = load_images(image_paths, self.config)

        if len(images) < 2:
            logger.error("成功加载的图像数量不足")
            return None

        # ---------- 接缝可视化初始化 ----------
        seam_viz = None
        if seam_visualize:
            from seam_visualizer import SeamVisualizer
            seam_viz = SeamVisualizer()
            seam_viz.initialize(images[0].shape)

        # ---------- 全局光束平差（可选） ----------
        if self.config.USE_BUNDLE_ADJUSTMENT and len(images) > 2:
            logger.info("[光束平差] 预计算所有相邻对的 H 矩阵...")
            homographies = []
            for i in range(len(images) - 1):
                H = self._compute_pair_homography(images[i], images[i + 1])
                if H is None:
                    logger.error("[光束平差] 图像 %d-%d 匹配失败", i, i + 1)
                    return None
                homographies.append(H)
            logger.info("[光束平差] 完成 %d 对 H 计算", len(homographies))

        # 开始顺序拼接
        result = images[0]
        for i in range(1, len(images)):
            logger.info(f"\n拼接第 {i+1}/{len(images)} 幅图像...")

            if seam_viz is not None:
                stitched, transforms = self.stitch_pair(
                    result, images[i], return_transforms=True
                )
                if stitched is None:
                    logger.error(f"拼接失败（图像 {i} 和 {i+1}）")
                    return None
                # 跟踪掩码：先 warp 已有掩码，再添加新源
                seam_viz.update_after_warp(
                    transforms['combined_H'], transforms['output_size']
                )
                h2, w2 = images[i].shape[:2]
                raw_mask = np.ones((h2, w2), dtype=np.uint8) * 255
                seam_viz.add_source_mask(
                    raw_mask, transforms['translation_H'], transforms['output_size']
                )
            else:
                stitched = self.stitch_pair(result, images[i])

            if stitched is None:
                logger.error(f"拼接失败（图像 {i} 和 {i+1}）")
                return None

            result = stitched

        # 所有图像拼接完成后，统一裁剪黑边
        result_uncropped = result
        result = crop_black_border(result, self.config)

        # 裁剪后同步掩码
        if seam_viz is not None and result.shape != result_uncropped.shape:
            gray = cv2.cvtColor(result_uncropped, cv2.COLOR_BGR2GRAY)
            _, binary = cv2.threshold(gray, self.config.BLACK_THRESHOLD, 255, cv2.THRESH_BINARY)
            coords = cv2.findNonZero(binary)
            if coords is not None:
                x, y, w, h = cv2.boundingRect(coords)
                seam_viz.crop_masks(x, y, w, h)

        # 生成接缝可视化
        if seam_viz is not None:
            out_dir = seam_output_dir or os.path.join(
                os.path.dirname(image_paths[0]), "seam_viz"
            )
            seam_viz.visualize(result, out_dir)

        logger.info("="*60)
        logger.info("所有图像拼接完成！")
        logger.info(f"最终全景图尺寸: {result.shape}")
        logger.info("="*60)

        return result

    def visualize_matches(self,
                         img1: np.ndarray,
                         img2: np.ndarray,
                         max_matches: int = 200) -> Optional[np.ndarray]:
        """
        可视化特征匹配结果（用于调试）

        Args:
            img1: 第一幅图像
            img2: 第二幅图像
            max_matches: 最大显示匹配点数量

        Returns:
            可视化图像
        """
        # 转灰度图进行特征检测
        if len(img1.shape) == 3:
            gray1 = cv2.cvtColor(img1, cv2.COLOR_BGR2GRAY)
        else:
            gray1 = img1
        if len(img2.shape) == 3:
            gray2 = cv2.cvtColor(img2, cv2.COLOR_BGR2GRAY)
        else:
            gray2 = img2

        # 特征检测
        kp1, desc1 = self.detector.detect_and_compute(gray1)
        kp2, desc2 = self.detector.detect_and_compute(gray2)

        if desc1 is None or desc2 is None:
            return None

        # 特征匹配
        matches = self.matcher.match_features(desc1, desc2)

        if len(matches) == 0:
            return None

        # 使用RANSAC筛选内点（方向一致的匹配）
        src_pts = np.float32([kp1[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        dst_pts = np.float32([kp2[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
        
        H, mask = cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, 5.0)
        
        if mask is not None:
            # 只保留内点（方向一致的匹配）
            inlier_matches = [m for m, msk in zip(matches, mask.ravel()) if msk == 1]
        else:
            inlier_matches = matches
        
        # 限制显示数量（保留最优质的前N个）
        # 按匹配距离排序，距离越小越好
        inlier_matches = sorted(inlier_matches, key=lambda x: x.distance)
        display_matches = inlier_matches[:max_matches]
        
        logger.info(f"可视化: 显示 {len(display_matches)}/{len(matches)} 个匹配点 (筛选后内点: {len(inlier_matches)})")

        # 绘制匹配结果 - 统一绿色
        img_matches = cv2.drawMatches(
            img1, kp1,
            img2, kp2,
            display_matches,
            None,
            matchColor=(0, 255, 0),  # 绿色连线
            singlePointColor=(0, 255, 0),  # 绿色特征点
            flags=cv2.DrawMatchesFlags_NOT_DRAW_SINGLE_POINTS
        )

        return img_matches


# ============================================================================
# Utility Functions
# ============================================================================

def check_data_format(image_path: str) -> bool:
    """
    检查图像文件格式是否正确

    Args:
        image_path: 图像文件路径

    Returns:
        True如果格式正确
    """
    if not os.path.exists(image_path):
        logger.error(f"文件不存在: {image_path}")
        return False

    img = cv2.imread(image_path)
    if img is None:
        logger.error(f"无法读取图像文件（格式不支持或文件损坏）: {image_path}")
        return False

    h, w = img.shape[:2]
    logger.info(f"图像格式检查通过: {w}x{h}")

    return True


def generate_synthetic_test_data(output_dir: str = "./test_data"):
    """
    生成测试用的合成图像

    用于验证算法的正确性

    Args:
        output_dir: 输出目录
    """
    os.makedirs(output_dir, exist_ok=True)

    # 创建测试图像（带重叠区域的条纹图案）
    img1 = np.zeros((400, 600, 3), dtype=np.uint8)

    # 绘制条纹
    for i in range(0, 600, 50):
        color = tuple(np.random.randint(0, 255, 3).tolist())
        cv2.rectangle(img1, (i, 0), (i+50, 400), color, -1)

    # 创建第二幅图像（平移并部分重叠）
    img2 = np.zeros((400, 600, 3), dtype=np.uint8)
    for i in range(100, 700, 50):
        if i < 600:
            color = tuple(np.random.randint(0, 255, 3).tolist())
            cv2.rectangle(img2, (i-100, 0), (i-50, 400), color, -1)

    # 保存
    cv2.imwrite(os.path.join(output_dir, "test_image_1.jpg"), img1)
    cv2.imwrite(os.path.join(output_dir, "test_image_2.jpg"), img2)

    logger.info(f"测试图像已生成到: {output_dir}")
    logger.info("  - test_image_1.jpg")
    logger.info("  - test_image_2.jpg")


# ============================================================================
# Main Execution
# ============================================================================

def main():
    """
    主函数 - 使用示例
    """
    # 配置参数
    config = StitchingConfig()

    # 创建拼接器
    stitcher = ImageStitcher(config)

    # 方式1: 拼接指定的图像列表
    image_list = [
        "path/to/image1.jpg",
        "path/to/image2.jpg",
        "path/to/image3.jpg"
    ]

    # 检查文件格式
    for img_path in image_list:
        if not check_data_format(img_path):
            logger.error(f"图像格式检查失败: {img_path}")
            return

    # 执行拼接
    result = stitcher.stitch_images(image_list)

    if result is not None:
        # 保存结果
        output_path = "panorama_result.jpg"
        cv2.imwrite(output_path, result)
        logger.info(f"全景图已保存: {output_path}")

        # 显示结果
        cv2.imshow("Panorama", result)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    # 方式2: 使用文件夹中的所有图像
    # image_dir = "path/to/images"
    # image_paths = sorted([os.path.join(image_dir, f)
    #                       for f in os.listdir(image_dir)
    #                       if f.endswith(('.jpg', '.png', '.jpeg'))])
    # result = stitcher.stitch_images(image_paths)


if __name__ == "__main__":
    # 生成测试数据
    print("生成测试数据...")
    generate_synthetic_test_data()

    # 运行测试
    print("\n运行拼接测试...")
    main()
