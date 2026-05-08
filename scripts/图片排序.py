#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
图片排序重命名脚本
==================

根据微信图片文件名自动识别顺序并重命名。

文件名格式示例：
    微信图片_20260116100916_162_169.jpg
    ├─ 时间戳: 20260116100916 (YYYYMMDDHHMMSS)
    ├─ 序号: 162
    └─ 总数: 169

使用方法：
    python sort.py [图片文件夹路径]
    
    默认处理 ./tunnel_images/ 文件夹
"""

import os
import re
import shutil
import argparse
from pathlib import Path


def parse_filename(filename: str) -> tuple:
    """
    解析微信图片文件名，提取排序信息
    
    Args:
        filename: 文件名，如 "微信图片_20260116100916_162_169.jpg"
    
    Returns:
        (时间戳, 序号, 总数) 或 None（解析失败时）
    """
    # 尝试匹配微信图片格式: 微信图片_时间戳_序号_总数.扩展名
    pattern = r'微信图片_(\d{14})_(\d+)_(\d+)\.(jpg|jpeg|png|bmp)'
    match = re.match(pattern, filename, re.IGNORECASE)
    
    if match:
        timestamp = match.group(1)  # 时间戳
        index = int(match.group(2))  # 序号
        total = int(match.group(3))  # 总数
        return (timestamp, index, total)
    
    # 尝试其他可能的格式（仅时间戳）
    pattern2 = r'.*?(\d{14}).*?\.(jpg|jpeg|png|bmp)'
    match2 = re.match(pattern2, filename, re.IGNORECASE)
    
    if match2:
        timestamp = match2.group(1)
        return (timestamp, 0, 0)  # 没有序号时用0
    
    return None


def get_sort_key(filename: str) -> tuple:
    """
    获取用于排序的键值
    
    优先使用序号排序，其次使用时间戳
    """
    parsed = parse_filename(filename)
    
    if parsed:
        timestamp, index, total = parsed
        # 优先按序号排序，如果序号为0则按时间戳
        if index > 0:
            return (0, index, timestamp)
        else:
            return (1, 0, timestamp)
    
    # 无法解析的文件放在最后，按文件名排序
    return (2, 0, filename)


def sort_and_rename(folder_path: str, dry_run: bool = False, output_folder: str = None):
    """
    排序并重命名图片
    
    Args:
        folder_path: 图片文件夹路径
        dry_run: 如果为True，只显示将进行的操作，不实际执行
        output_folder: 输出文件夹（如果指定，会复制到新位置而非原地重命名）
    """
    folder = Path(r"E:\研究生\毕业相关\大论文\代码\全景图拼接复现\未整理图片")
    
    if not folder.exists():
        print(f"❌ 错误：文件夹不存在 - {folder_path}")
        return False
    
    # 获取所有图片文件
    image_extensions = {'.jpg', '.jpeg', '.png', '.bmp'}
    image_files = [
        f for f in folder.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ]
    
    if len(image_files) == 0:
        print(f"❌ 错误：在 {folder_path} 中未找到图片文件")
        return False
    
    print(f"找到 {len(image_files)} 个图片文件")
    print()
    
    # 解析并排序
    sorted_files = sorted(image_files, key=lambda f: get_sort_key(f.name))
    
    # 显示排序结果
    print("=" * 60)
    print("排序结果预览：")
    print("=" * 60)
    
    rename_plan = []
    for i, file in enumerate(sorted_files, 1):
        parsed = parse_filename(file.name)
        if parsed:
            timestamp, index, total = parsed
            info = f"序号={index}" if index > 0 else f"时间戳={timestamp}"
        else:
            info = "无法解析"
        
        new_name = f"{i}{file.suffix.lower()}"
        rename_plan.append((file, new_name))
        
        print(f"  {i:3d}. {file.name}")
        print(f"       → {new_name} ({info})")
    
    print()
    print("=" * 60)
    
    if dry_run:
        print("【预览模式】以上为预览，未实际执行重命名")
        return True
    
    # 确认执行
    print(f"即将重命名 {len(rename_plan)} 个文件")
    confirm = input("确认执行？(y/N): ").strip().lower()
    
    if confirm != 'y':
        print("已取消操作")
        return False
    
    # 执行重命名
    print()
    print("正在重命名...")
    
    # 确定目标文件夹
    if output_folder:
        target_folder = Path(output_folder)
        target_folder.mkdir(parents=True, exist_ok=True)
    else:
        target_folder = folder
    
    # 为避免同名冲突，先重命名为临时文件
    temp_names = []
    for file, new_name in rename_plan:
        temp_name = f"_temp_{new_name}"
        temp_path = target_folder / temp_name
        
        if output_folder:
            shutil.copy2(file, temp_path)
        else:
            file.rename(temp_path)
        
        temp_names.append((temp_path, new_name))
    
    # 然后重命名为最终名称
    for temp_path, final_name in temp_names:
        final_path = target_folder / final_name
        temp_path.rename(final_path)
        print(f"  ✓ {final_name}")
    
    print()
    print(f"✅ 完成！已重命名 {len(rename_plan)} 个文件")
    
    if output_folder:
        print(f"   输出位置：{output_folder}")
    
    return True


def main():
    parser = argparse.ArgumentParser(
        description='图片排序重命名工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例：
  python sort.py                           # 处理 ./tunnel_images/
  python sort.py ./my_images/              # 处理指定文件夹
  python sort.py ./my_images/ --dry-run    # 预览不执行
  python sort.py ./my_images/ -o ./sorted/ # 输出到新文件夹
        """
    )
    
    parser.add_argument(
        'folder',
        nargs='?',
        default='./tunnel_images/',
        help='图片文件夹路径（默认：./tunnel_images/）'
    )
    
    parser.add_argument(
        '--dry-run', '-n',
        action='store_true',
        help='预览模式：只显示将进行的操作，不实际执行'
    )
    
    parser.add_argument(
        '--output', '-o',
        type=str,
        default=None,
        help='输出文件夹（如果指定，会复制到新位置而非原地重命名）'
    )
    
    args = parser.parse_args()
    
    print("=" * 60)
    print("图片排序重命名工具")
    print("=" * 60)
    print()
    print(f"输入文件夹：{args.folder}")
    if args.output:
        print(f"输出文件夹：{args.output}")
    if args.dry_run:
        print("模式：预览（不执行）")
    print()
    
    success = sort_and_rename(
        args.folder,
        dry_run=args.dry_run,
        output_folder=args.output
    )
    
    return 0 if success else 1


if __name__ == "__main__":
    exit(main())
