import os
import cv2
from image_stitching import ImageStitcher

# 图像文件夹
image_folder = "./sorted_images/"
output_folder = "./output/"
# 获取所有图像文件（按文件名排序）
image_files = sorted([
    os.path.join(image_folder, f)
    for f in os.listdir(image_folder)
    if f.endswith(('.jpg', '.png', '.jpeg'))
])

print(f"找到 {len(image_files)} 幅图像")

# 创建拼接器
stitcher = ImageStitcher()

# 执行拼接
result = stitcher.stitch_images(image_files)

if result is not None:
    # 确保输出文件夹存在
    os.makedirs(output_folder, exist_ok=True)
    
    output_path = os.path.join(output_folder, "panorama-doorway.jpg")
    success = cv2.imwrite(output_path, result)
    
    if success:
        print(f"✅ 全景图已保存：{output_path}")
    else:
        print(f"❌ 保存失败，请检查路径：{output_path}")
else:
    print("❌ 拼接失败，没有生成结果")