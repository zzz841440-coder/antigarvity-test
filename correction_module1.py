"""
矫正模块1 - 图像畸变矫正 + 透视矫正
=====================================

将「图片矫正模块」打包为可调用的函数，供拼接流水线使用。
不修改矫正模块原始源文件，通过 sys.path 引入。

使用方式:
    from correction_module1 import correct_images, correct_single_image

    # 批量矫正
    corrected_paths = correct_images(
        input_dir="原始图片目录",
        output_dir="矫正输出目录",
        calibration_file="calibration.npz",
        config_file="config.yaml"
    )

    # 单张矫正
    img_corrected = correct_single_image(img, calibration_file="calibration.npz")
"""

import os
import sys
import logging
from pathlib import Path
from typing import List, Optional, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 路径常量：指向矫正模块源码和资源
# ---------------------------------------------------------------------------
_CORRECTION_MODULE_ROOT = Path(
    r"E:\研究生\毕业相关\大论文\代码\第一步技术选型\图片矫正模块"
)
_CORRECTION_SRC = _CORRECTION_MODULE_ROOT / "src"
_CORRECTION_CONFIG = _CORRECTION_MODULE_ROOT / "config.yaml"
_CORRECTION_CALIBRATION = _CORRECTION_MODULE_ROOT / "output" / "calibration.npz"
_CORRECTION_REFERENCE = _CORRECTION_MODULE_ROOT / "数据" / "参考.jpg"

# 是否已经添加过 sys.path
_path_added = False


def _ensure_importable():
    """将矫正模块 src 目录加入 sys.path（只加一次）"""
    global _path_added
    if not _path_added:
        src_str = str(_CORRECTION_SRC.resolve())
        if src_str not in sys.path:
            sys.path.insert(0, src_str)
        _path_added = True


# ---------------------------------------------------------------------------
# 惰性导入：只在真正调用时才 import 矫正模块
# ---------------------------------------------------------------------------
_calibration_mod = None
_feature_correction_mod = None
_aruco_mod = None
_perspective_mod = None
_undistort_mod = None


def _get_calibration():
    global _calibration_mod
    if _calibration_mod is None:
        _ensure_importable()
        import calibration
        _calibration_mod = calibration
    return _calibration_mod


def _get_feature_correction():
    global _feature_correction_mod
    if _feature_correction_mod is None:
        _ensure_importable()
        import feature_correction
        _feature_correction_mod = feature_correction
    return _feature_correction_mod


def _get_perspective():
    global _perspective_mod
    if _perspective_mod is None:
        _ensure_importable()
        import perspective_correction
        _perspective_mod = perspective_correction
    return _perspective_mod


def _get_undistort():
    global _undistort_mod
    if _undistort_mod is None:
        _ensure_importable()
        import undistort
        _undistort_mod = undistort
    return _undistort_mod


# ---------------------------------------------------------------------------
# 中文路径读写
# ---------------------------------------------------------------------------

def imread_chinese(path: str) -> np.ndarray:
    """读取中文路径图片"""
    path = str(Path(path).resolve())
    img_array = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(img_array, cv2.IMREAD_COLOR)


def imwrite_chinese(path: str, img: np.ndarray) -> bool:
    """保存图片到中文路径"""
    path = str(Path(path).resolve())
    ext = Path(path).suffix
    ok, encoded = cv2.imencode(ext, img)
    if ok:
        encoded.tofile(path)
    return ok


# ---------------------------------------------------------------------------
# 核心函数
# ---------------------------------------------------------------------------

def correct_images(
    input_dir: str,
    output_dir: str,
    calibration_file: Optional[str] = None,
    config_file: Optional[str] = None,
    reference_image: Optional[str] = None,
    method: str = "feature",
) -> List[str]:
    """
    批量矫正图片（畸变矫正 + 透视矫正）。

    Args:
        input_dir:        原始图片目录
        output_dir:       矫正后输出目录
        calibration_file: 标定文件 (.npz)，默认使用矫正模块自带的
        config_file:      配置文件 (.yaml)，默认使用矫正模块自带的
        reference_image:  参考图路径，默认使用矫正模块自带的
        method:           透视矫正方法，"feature"（特征点）或 "aruco"（ArUco标记）

    Returns:
        矫正成功的图片路径列表
    """
    calibration_file = calibration_file or str(_CORRECTION_CALIBRATION)
    config_file = config_file or str(_CORRECTION_CONFIG)
    reference_image = reference_image or str(_CORRECTION_REFERENCE)

    # 参数校验
    if not os.path.exists(calibration_file):
        raise FileNotFoundError(f"标定文件不存在: {calibration_file}")
    if not os.path.exists(config_file):
        raise FileNotFoundError(f"配置文件不存在: {config_file}")

    output_path = Path(output_dir).resolve()  # 在 chdir 前解析为绝对路径
    output_path.mkdir(parents=True, exist_ok=True)

    # 矫正模块的 config.yaml 中路径是相对路径，需要临时切换工作目录
    _orig_cwd = os.getcwd()
    os.chdir(str(_CORRECTION_MODULE_ROOT.resolve()))

    try:
        # 1. 加载标定
        logger.info("[矫正模块1] 加载相机标定: %s", calibration_file)
        calib = _get_calibration()
        calibrator = calib.CameraCalibration.load(calibration_file)
        logger.info("  重投影误差: %.4f 像素", calibrator.reprojection_error)

        # 2. 选择透视矫正方法
        if method == "aruco":
            logger.info("[矫正模块1] 使用 ArUco 标记透视矫正")
            persp = _get_perspective()
            corrector = persp.PerspectiveCorrector(config_file, calibrator)
        else:
            logger.info("[矫正模块1] 使用特征点透视矫正")
            feat = _get_feature_correction()
            corrector = feat.FeatureCorrector(config_file, calibrator)

        # 3. 收集图片
        input_path = Path(input_dir)
        exts = {'.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.JPG', '.PNG'}
        image_files = sorted(
            f for f in input_path.rglob("*") if f.suffix in exts
        )
        # 过滤参考图
        image_files = [f for f in image_files if '参考' not in f.name]

        logger.info("[矫正模块1] 找到 %d 张待处理图片", len(image_files))
        if not image_files:
            logger.warning("未找到图片，返回空列表")
            return []

        # 4. 逐张处理
        corrected_paths = []
        success, partial, failed = 0, 0, 0

        for i, img_file in enumerate(image_files):
            rel = img_file.relative_to(input_path)
            logger.info("  [%d/%d] %s", i + 1, len(image_files), rel)

            try:
                img = imread_chinese(str(img_file))
                if img is None:
                    logger.warning("    无法读取，跳过")
                    failed += 1
                    continue

                # 畸变矫正
                undistorted = cv2.undistort(
                    img, calibrator.camera_matrix, calibrator.dist_coeffs
                )

                # 透视矫正
                corrected, H = corrector.correct(undistorted)

                if H is not None:
                    out_file = output_path / rel
                    out_file.parent.mkdir(parents=True, exist_ok=True)
                    imwrite_chinese(str(out_file), corrected)
                    corrected_paths.append(str(out_file))
                    success += 1
                    logger.info("    OK -> %s", out_file.name)
                else:
                    # 仅畸变矫正
                    out_file = output_path / f"{rel.stem}_undistort{rel.suffix}"
                    out_file.parent.mkdir(parents=True, exist_ok=True)
                    imwrite_chinese(str(out_file), undistorted)
                    corrected_paths.append(str(out_file))
                    partial += 1
                    logger.info("    PARTIAL（仅畸变矫正）-> %s", out_file.name)

            except Exception as e:
                logger.error("    ERROR: %s", e)
                failed += 1

        logger.info(
            "[矫正模块1] 完成: 成功=%d 部分=%d 失败=%d / 总计=%d",
            success, partial, failed, len(image_files)
        )
        return corrected_paths

    finally:
        os.chdir(_orig_cwd)


def correct_single_image(
    img: np.ndarray,
    calibration_file: Optional[str] = None,
    config_file: Optional[str] = None,
    method: str = "feature",
) -> Tuple[np.ndarray, Optional[np.ndarray]]:
    """
    矫正单张图片（已加载到内存的 numpy 数组）。

    Args:
        img:              BGR 图像数组
        calibration_file: 标定文件路径
        config_file:      配置文件路径
        method:           "feature" 或 "aruco"

    Returns:
        (矫正后图像, 单应性矩阵)
    """
    calibration_file = calibration_file or str(_CORRECTION_CALIBRATION)
    config_file = config_file or str(_CORRECTION_CONFIG)

    if not os.path.exists(calibration_file):
        raise FileNotFoundError(f"标定文件不存在: {calibration_file}")

    _orig_cwd = os.getcwd()
    os.chdir(str(_CORRECTION_MODULE_ROOT.resolve()))
    try:
        calib = _get_calibration()
        calibrator = calib.CameraCalibration.load(calibration_file)

        # 畸变矫正
        undistorted = cv2.undistort(
            img, calibrator.camera_matrix, calibrator.dist_coeffs
        )

        # 透视矫正
        if method == "aruco":
            persp = _get_perspective()
            corrector = persp.PerspectiveCorrector(config_file, calibrator)
        else:
            feat = _get_feature_correction()
            corrector = feat.FeatureCorrector(config_file, calibrator)

        corrected, H = corrector.correct(undistorted)
        return corrected, H
    finally:
        os.chdir(_orig_cwd)


def check_correction_available() -> Tuple[bool, str]:
    """
    检查矫正模块是否可用（标定文件、配置文件、参考图是否齐全）。

    Returns:
        (是否可用, 说明信息)
    """
    issues = []

    if not _CORRECTION_MODULE_ROOT.exists():
        return False, f"矫正模块目录不存在: {_CORRECTION_MODULE_ROOT}"

    if not _CORRECTION_SRC.exists():
        issues.append(f"src 目录不存在: {_CORRECTION_SRC}")

    if not _CORRECTION_CONFIG.exists():
        issues.append(f"config.yaml 不存在: {_CORRECTION_CONFIG}")

    if not _CORRECTION_CALIBRATION.exists():
        issues.append(f"标定文件不存在: {_CORRECTION_CALIBRATION}")

    if not _CORRECTION_REFERENCE.exists():
        issues.append(f"参考图不存在: {_CORRECTION_REFERENCE}")

    if issues:
        return False, "矫正模块不可用: " + "; ".join(issues)

    return True, "矫正模块就绪"
