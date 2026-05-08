"""
接缝可视化模块
==================
参考: OpenStitching/stitching 项目
源码: https://github.com/OpenStitching/stitching/blob/master/stitching/seam_finder.py

功能:
- 在拼接过程中跟踪各源图像的贡献区域掩码
- 生成接缝线可视化 (红色线条标注接缝位置)
- 生成彩色区域可视化 (不同颜色标注各源图像贡献区域)
- 生成各源图像独立掩码可视化
"""

import os
import logging
import numpy as np
import cv2
from typing import List, Optional, Dict

logger = logging.getLogger(__name__)


def imwrite_chinese(path: str, img: np.ndarray) -> bool:
    """保存图片（支持中文路径）"""
    ext = os.path.splitext(path)[1]
    success, encoded = cv2.imencode(ext, img)
    if success:
        encoded.tofile(path)
        return True
    return False


class SeamVisualizer:
    """
    接缝可视化器

    适配本项目的顺序拼接流程。在拼接过程中跟踪各源图像的贡献区域，
    拼接完成后生成接缝可视化结果。

    核心思路:
        对每张源图像维护一个二值掩码，随拼接流程同步 warp，
    最终每张掩码标记了该源图像在全景图中的贡献区域。

    使用方式 (配合 ImageStitcher):
        stitcher = ImageStitcher()
        result = stitcher.stitch_images(
            paths, seam_visualize=True, output_dir='./output'
        )

    使用方式 (手动):
        viz = SeamVisualizer()
        viz.initialize(first_img)
        # 每次拼接后更新:
        viz.update_after_warp(combined_H, output_size)
        viz.add_source_mask(raw_mask, translation_H, output_size)
        # 最终生成可视化:
        viz.visualize(panorama, output_dir)
    """

    COLORS = [
        (255, 0, 0),     # Blue
        (0, 0, 255),     # Red
        (0, 255, 0),     # Green
        (0, 255, 255),   # Yellow
        (255, 0, 255),   # Magenta
        (255, 255, 0),   # Cyan
        (128, 128, 255), # Pink
        (128, 255, 128), # Light Green
        (255, 128, 128), # Light Blue
    ]

    def __init__(self):
        self._masks: List[np.ndarray] = []
        self._size: Optional[tuple] = None  # (w, h)

    def initialize(self, img_shape):
        """初始化，记录第一张图像的掩码"""
        h, w = int(img_shape[0]), int(img_shape[1])
        mask = np.ones((h, w), dtype=np.uint8) * 255
        self._masks = [mask]
        self._size = (w, h)
        logger.info("[SeamViz] 初始化: 源图像 #1, 尺寸 %dx%d", w, h)

    def update_after_warp(self, combined_H: np.ndarray, output_size: tuple):
        """
        累积结果被 warp 后，对所有已记录掩码施加相同变换。

        Args:
            combined_H: translation.dot(H) — warp_and_blend 对 img1
                        （即累积结果）施加的完整透视变换
            output_size: (width, height)
        """
        warped = []
        for i, mask in enumerate(self._masks):
            w = cv2.warpPerspective(
                mask, combined_H, output_size,
                flags=cv2.INTER_NEAREST,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            warped.append(w)
        self._masks = warped
        self._size = output_size
        logger.debug("[SeamViz] Warp 全部 %d 个掩码 -> %s", len(self._masks), output_size)

    def add_source_mask(self, mask: np.ndarray,
                        translation_H: np.ndarray, output_size: tuple):
        """
        添加新源图像的掩码。

        Args:
            mask: 源图像有效区域掩码 (uint8, 255=有效)
            translation_H: warp_and_blend 对 img2 的平移矩阵
            output_size: (width, height)
        """
        warped = cv2.warpPerspective(
            mask, translation_H, output_size,
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        self._masks.append(warped)
        idx = len(self._masks)
        logger.info("[SeamViz] 添加源图像 #%d, 尺寸 %s", idx, output_size)

    def crop_masks(self, x: int, y: int, w: int, h: int):
        """裁剪所有掩码（与 crop_black_border 同步）"""
        self._masks = [m[y:y+h, x:x+w] for m in self._masks]
        self._size = (w, h)
        logger.debug("[SeamViz] 掩码裁剪 -> %dx%d", w, h)

    # ------------------------------------------------------------------
    # 查询
    # ------------------------------------------------------------------

    def get_overlap_mask(self) -> Optional[np.ndarray]:
        """获取所有重叠区域的组合掩码（已二值化，消除插值伪影）"""
        if not self._masks:
            return None
        count = np.zeros_like(self._masks[0], dtype=np.int32)
        for m in self._masks:
            count += (m > 0).astype(np.int32)
        overlap = ((count >= 2).astype(np.uint8)) * 255
        # 二值化消除 warpPerspective 亚像素插值伪影
        _, overlap = cv2.threshold(overlap, 127, 255, cv2.THRESH_BINARY)
        return overlap

    def get_seam_boundary(self) -> Optional[np.ndarray]:
        """
        获取接缝边界（不同源图像区域之间的像素级边界）。
        返回 uint8 二值图, 255=边界。
        """
        if len(self._masks) < 2:
            return None
        h, w = self._size[1], self._size[0]
        label = np.zeros((h, w), dtype=np.int32)
        for i, m in enumerate(self._masks):
            label[m > 0] = i + 1

        boundary = np.zeros((h, w), dtype=np.uint8)
        dx = np.abs(np.diff(label, axis=1))
        dy = np.abs(np.diff(label, axis=0))
        boundary[:, :-1][dx > 0] = 255
        boundary[:-1, :][dy > 0] = 255
        return boundary

    def create_colored_mask(self) -> Optional[np.ndarray]:
        """
        创建彩色掩码 — 每个像素按其主要贡献源图像着色。

        与简单覆盖不同，这里按"每个像素归入最近源"策略分配颜色，
        避免后添加的掩码覆盖先添加的。
        Adapted from OpenStitching SeamFinder.blend_seam_masks()
        """
        if not self._masks:
            return None
        h, w = self._size[1], self._size[0]
        # 构建 label 图：每个像素取距离最近的源图像编号
        label = np.zeros((h, w), dtype=np.int32)
        min_dist = np.full((h, w), np.iinfo(np.int32).max, dtype=np.int32)
        for i, m in enumerate(self._masks):
            dist = cv2.distanceTransform(
                255 - m, cv2.DIST_L2, 5
            ).astype(np.int32)
            closer = dist < min_dist
            label[closer] = i + 1
            min_dist[closer] = dist[closer]

        colored = np.zeros((h, w, 3), dtype=np.uint8)
        for i in range(len(self._masks)):
            color = self.COLORS[i % len(self.COLORS)]
            region = label == (i + 1)
            for c in range(3):
                colored[:, :, c][region] = color[c]
        return colored

    # ------------------------------------------------------------------
    # 可视化方法 (adapted from OpenStitching SeamFinder)
    # ------------------------------------------------------------------

    @staticmethod
    def draw_seam_lines(panorama, seam_mask, linesize=2,
                        color=(0, 0, 255)):
        """
        在全景图上绘制接缝线。

        Adapted from OpenStitching SeamFinder.draw_seam_lines()
        使用 Canny 边缘检测从接缝掩码中提取线条，叠加到全景图上。

        Args:
            panorama:  (H, W, 3)
            seam_mask: (H, W) uint8, 255=接缝区域
            linesize:  线宽
            color:     BGR 颜色
        """
        lines = SeamVisualizer.extract_seam_lines(seam_mask, linesize)
        result = panorama.copy()
        result[lines == 255] = color
        return result

    @staticmethod
    def extract_seam_lines(seam_mask, linesize=1):
        """
        从接缝掩码提取接缝线 (Canny + 去除边界噪点 + 膨胀)。

        Adapted from OpenStitching SeamFinder.extract_seam_lines()
        """
        mask_u8 = seam_mask.astype(np.uint8)
        edges = cv2.Canny(mask_u8, 100, 200)

        # 去除掩码自身边界处的假边缘
        ys, xs = np.where(edges == 255)
        if len(ys) > 0:
            edges = _remove_border_noise(edges, ys, xs, mask_u8)

        if linesize > 1:
            k = linesize * 2 - 1
            kernel = np.ones((k, k), np.uint8)
            edges = cv2.dilate(edges, kernel)
        return edges

    @staticmethod
    def draw_seam_polygons(panorama, colored_mask, alpha=0.3):
        """
        在全景图上叠加彩色区域。

        Adapted from OpenStitching SeamFinder.draw_seam_polygons()
        """
        return cv2.addWeighted(panorama, 1.0 - alpha, colored_mask, alpha, 0.0)

    # ------------------------------------------------------------------
    # 一键可视化 & 保存
    # ------------------------------------------------------------------

    def visualize(self, panorama, output_dir: str,
                  prefix: str = "") -> Dict[str, str]:
        """
        生成全部接缝可视化并保存到 output_dir。

        Returns:
            dict{name: filepath}
        """
        os.makedirs(output_dir, exist_ok=True)
        results = {}

        # 1. 彩色掩码
        colored = self.create_colored_mask()
        if colored is not None:
            p = os.path.join(output_dir, f"{prefix}seam_colored_mask.jpg")
            imwrite_chinese(p, colored)
            results["colored_mask"] = p

            # 2. 叠加彩色区域
            polygons = self.draw_seam_polygons(panorama, colored, alpha=0.3)
            p = os.path.join(output_dir, f"{prefix}seam_polygons.jpg")
            imwrite_chinese(p, polygons)
            results["seam_polygons"] = p

        # 3. 接缝线 (直接使用 label boundary，不经 Canny)
        boundary = self.get_seam_boundary()
        if boundary is not None:
            # 红色接缝线
            lines_img = panorama.copy()
            seam_linesize = 2
            if seam_linesize > 1:
                k = seam_linesize * 2 - 1
                kernel = np.ones((k, k), np.uint8)
                boundary_dilated = cv2.dilate(boundary, kernel)
            else:
                boundary_dilated = boundary
            lines_img[boundary_dilated == 255] = (0, 0, 255)
            p = os.path.join(output_dir, f"{prefix}seam_lines.jpg")
            imwrite_chinese(p, lines_img)
            results["seam_lines"] = p

            # 绿色接缝边界
            boundary_img = panorama.copy()
            boundary_img[boundary_dilated == 255] = (0, 255, 0)
            p = os.path.join(output_dir, f"{prefix}seam_boundary.jpg")
            imwrite_chinese(p, boundary_img)
            results["seam_boundary"] = p

        # 4. 重叠区域掩码
        overlap = self.get_overlap_mask()
        if overlap is not None:
            p = os.path.join(output_dir, f"{prefix}seam_overlap_mask.jpg")
            imwrite_chinese(p, overlap)
            results["overlap_mask"] = p

        # 5. 各源图像掩码
        for i, m in enumerate(self._masks):
            vis = cv2.cvtColor(m, cv2.COLOR_GRAY2BGR)
            c = self.COLORS[i % len(self.COLORS)]
            vis[m > 0] = c
            p = os.path.join(output_dir, f"{prefix}source_{i+1}_mask.jpg")
            imwrite_chinese(p, vis)
            results[f"source_{i+1}_mask"] = p

        logger.info("[SeamViz] 可视化结果已保存到: %s", output_dir)
        for name, path in results.items():
            logger.info("  %s: %s", name, path)

        return results


# ======================================================================
# 内部辅助函数 (adapted from OpenStitching)
# ======================================================================

def _remove_border_noise(edges, ys, xs, mask):
    """
    移除掩码边界处的假边缘像素。

    Adapted from OpenStitching remove_invalid_line_pixels()
    """
    result = edges.copy()
    h, w = mask.shape[:2]
    for y, x in zip(ys, xs):
        if _pixel_at_mask_border(mask, y, x, h, w):
            result[y, x] = 0
    return result


def _pixel_at_mask_border(mask, y, x, h, w):
    """像素或其 4-邻域中有黑色(掩码外) → 视为假边缘"""
    for dy, dx in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0)):
        ny, nx = y + dy, x + dx
        if not (0 <= ny < h and 0 <= nx < w):
            return True
        if mask[ny, nx] == 0:
            return True
    return False
