import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import cv2
from image_stitching import ImageStitcher

stitcher = ImageStitcher()
path = "./sorted_images-1/"
# 读取两幅图像
img1 = cv2.imread(path + "1.jpg")
img2 = cv2.imread(path + "2.jpg")

# 可视化匹配结果
vis_img = stitcher.visualize_matches(img1, img2)

if vis_img is not None:
    # 缩放以便查看
    h, w = vis_img.shape[:2]
    vis_img = cv2.resize(vis_img, (w//2, h//2))

    cv2.imshow("Feature Matches", vis_img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()

    # 保存可视化结果
    cv2.imwrite("matches_visualization.jpg", vis_img)