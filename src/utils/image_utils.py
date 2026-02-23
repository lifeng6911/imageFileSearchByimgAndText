"""
图像处理工具模块
"""
from PIL import Image
import numpy as np
from typing import Tuple
from src.config import config
from src.utils.logger import logger


class ImageUtils:
    """图像处理工具类"""

    @staticmethod
    def load_image(image_path: str) -> Image.Image:
        """
        加载图片

        Args:
            image_path: 图片路径

        Returns:
            PIL Image对象
        """
        try:
            image = Image.open(image_path)
            # 转换为RGB模式
            if image.mode != 'RGB':
                image = image.convert('RGB')
            return image
        except Exception as e:
            logger.error(f"加载图片失败 {image_path}: {e}")
            return None

    @staticmethod
    def get_image_size(image_path: str) -> Tuple[int, int]:
        """
        获取图片尺寸

        Args:
            image_path: 图片路径

        Returns:
            (width, height)
        """
        try:
            with Image.open(image_path) as img:
                return img.size
        except Exception as e:
            logger.error(f"获取图片尺寸失败 {image_path}: {e}")
            return (0, 0)

    @staticmethod
    def validate_image(image_path: str) -> bool:
        """
        验证图片是否有效

        Args:
            image_path: 图片路径

        Returns:
            是否有效
        """
        try:
            with Image.open(image_path) as img:
                img.verify()
            return True
        except Exception as e:
            logger.warning(f"图片验证失败 {image_path}: {e}")
            return False

    @staticmethod
    def create_thumbnail(image_path: str, size: Tuple[int, int] = None) -> Image.Image:
        """
        创建缩略图

        Args:
            image_path: 图片路径
            size: 缩略图尺寸

        Returns:
            缩略图Image对象
        """
        if size is None:
            size = tuple(config.get('image.thumbnail_size', [300, 300]))

        try:
            image = Image.open(image_path)
            image.thumbnail(size, Image.Resampling.LANCZOS)
            return image
        except Exception as e:
            logger.error(f"创建缩略图失败 {image_path}: {e}")
            return None

    @staticmethod
    def resize_image(image: Image.Image, max_size: int = 1024) -> Image.Image:
        """
        调整图片大小（保持宽高比）

        Args:
            image: PIL Image对象
            max_size: 最大边长

        Returns:
            调整后的Image对象
        """
        try:
            width, height = image.size
            if max(width, height) <= max_size:
                return image

            if width > height:
                new_width = max_size
                new_height = int(height * max_size / width)
            else:
                new_height = max_size
                new_width = int(width * max_size / height)

            return image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        except Exception as e:
            logger.error(f"调整图片大小失败: {e}")
            return image
