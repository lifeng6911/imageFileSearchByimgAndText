"""
文件工具模块
"""
import os
import hashlib
from pathlib import Path
from typing import List, Set
from src.config import config
from src.utils.logger import logger


class FileUtils:
    """文件工具类"""

    @staticmethod
    def get_supported_formats() -> Set[str]:
        """获取支持的图片格式"""
        formats = config.get('image.supported_formats', [])
        return set(fmt.lower() for fmt in formats)

    @staticmethod
    def is_image_file(file_path: str) -> bool:
        """判断是否为支持的图片文件"""
        ext = Path(file_path).suffix.lower()
        return ext in FileUtils.get_supported_formats()

    @staticmethod
    def scan_images(directory: str) -> List[str]:
        """
        扫描目录下的所有图片文件

        Args:
            directory: 目录路径

        Returns:
            图片文件路径列表
        """
        if not os.path.exists(directory):
            logger.error(f"目录不存在: {directory}")
            return []

        image_files = []
        supported_formats = FileUtils.get_supported_formats()

        try:
            for root, _, files in os.walk(directory):
                for file in files:
                    if Path(file).suffix.lower() in supported_formats:
                        full_path = os.path.join(root, file)
                        image_files.append(full_path)

            logger.info(f"扫描完成，找到 {len(image_files)} 个图片文件")
            return image_files

        except Exception as e:
            logger.error(f"扫描目录失败: {e}", exc_info=True)
            return []

    @staticmethod
    def calculate_file_hash(file_path: str) -> str:
        """
        计算文件的MD5哈希值

        Args:
            file_path: 文件路径

        Returns:
            MD5哈希值
        """
        try:
            hash_md5 = hashlib.md5()
            with open(file_path, "rb") as f:
                for chunk in iter(lambda: f.read(4096), b""):
                    hash_md5.update(chunk)
            return hash_md5.hexdigest()
        except Exception as e:
            logger.error(f"计算文件哈希失败 {file_path}: {e}")
            return ""

    @staticmethod
    def get_file_info(file_path: str) -> dict:
        """
        获取文件信息

        Args:
            file_path: 文件路径

        Returns:
            文件信息字典
        """
        try:
            stat = os.stat(file_path)
            return {
                'path': file_path,
                'name': os.path.basename(file_path),
                'size': stat.st_size,
                'mtime': stat.st_mtime,
                'hash': FileUtils.calculate_file_hash(file_path)
            }
        except Exception as e:
            logger.error(f"获取文件信息失败 {file_path}: {e}")
            return None

    @staticmethod
    def validate_directory(directory: str) -> bool:
        """
        验证目录是否有效

        Args:
            directory: 目录路径

        Returns:
            是否有效
        """
        if not directory:
            return False

        path = Path(directory)
        if not path.exists():
            logger.warning(f"目录不存在: {directory}")
            return False

        if not path.is_dir():
            logger.warning(f"路径不是目录: {directory}")
            return False

        if not os.access(directory, os.R_OK):
            logger.warning(f"目录无读取权限: {directory}")
            return False

        return True
