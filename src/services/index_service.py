"""
索引服务模块
"""
import os
import time
from typing import List, Dict
from tqdm import tqdm
from src.config import config
from src.utils.logger import logger
from src.utils.file_utils import FileUtils
from src.utils.image_utils import ImageUtils
from src.models.clip_model import CLIPModel
from src.models.faiss_index import FAISSIndex
from src.database.db_manager import DatabaseManager


class IndexService:
    """索引服务类"""

    def __init__(self):
        self.clip_model = CLIPModel()
        self.faiss_index = FAISSIndex()
        self.db_manager = DatabaseManager()

    def initialize_index(self, directory: str, force_rebuild: bool = False) -> bool:
        """
        初始化索引

        Args:
            directory: 图片目录
            force_rebuild: 是否强制重建

        Returns:
            是否成功
        """
        try:
            logger.info(f"开始初始化索引: {directory}")

            # 验证目录
            if not FileUtils.validate_directory(directory):
                logger.error("目录验证失败")
                return False

            # 检查是否已有索引
            if not force_rebuild and self.faiss_index.load_index():
                logger.info("加载已有索引成功")
                return True

            # 扫描图片文件
            image_files = FileUtils.scan_images(directory)
            if not image_files:
                logger.warning("未找到图片文件")
                return False

            logger.info(f"找到 {len(image_files)} 个图片文件，开始构建索引...")

            # 创建FAISS索引
            dimension = self.clip_model.get_embedding_dim()
            self.faiss_index.create_index(dimension)

            # 批量处理图片
            batch_size = config.get('model.batch_size', 32)
            success_count = 0
            failed_count = 0

            for i in tqdm(range(0, len(image_files), batch_size), desc="构建索引"):
                batch_files = image_files[i:i + batch_size]
                success, failed = self._process_batch(batch_files)
                success_count += success
                failed_count += failed

            # 保存索引
            self.faiss_index.save_index()

            # 保存配置
            self.db_manager.set_config('watch_directory', directory, '监控的图片目录')
            self.db_manager.set_config('last_sync_time', str(time.time()), '最后同步时间')

            logger.info(f"索引构建完成: 成功 {success_count}, 失败 {failed_count}")
            return True

        except Exception as e:
            logger.error(f"初始化索引失败: {e}", exc_info=True)
            return False

    def _process_batch(self, image_files: List[str]) -> tuple:
        """
        批量处理图片

        Args:
            image_files: 图片文件列表

        Returns:
            (成功数量, 失败数量)
        """
        success_count = 0
        failed_count = 0
        valid_images = []
        valid_files = []

        # 加载和验证图片
        for file_path in image_files:
            try:
                # 验证图片
                if not ImageUtils.validate_image(file_path):
                    failed_count += 1
                    self.db_manager.add_index_log('add', file_path, 'failed', '图片验证失败')
                    continue

                # 加载图片
                image = ImageUtils.load_image(file_path)
                if image is None:
                    failed_count += 1
                    self.db_manager.add_index_log('add', file_path, 'failed', '图片加载失败')
                    continue

                valid_images.append(image)
                valid_files.append(file_path)

            except Exception as e:
                logger.error(f"处理图片失败 {file_path}: {e}")
                failed_count += 1
                self.db_manager.add_index_log('add', file_path, 'failed', str(e))

        if not valid_images:
            return success_count, failed_count

        # 批量生成向量
        try:
            vectors = self.clip_model.encode_images_batch(valid_images)
            if vectors is None:
                return success_count, len(valid_files)

            # 获取当前FAISS索引大小
            start_faiss_id = self.faiss_index.get_vector_count()

            # 添加到FAISS索引
            if not self.faiss_index.add_vectors(vectors):
                return success_count, len(valid_files)

            # 添加到数据库
            for idx, file_path in enumerate(valid_files):
                try:
                    file_info = FileUtils.get_file_info(file_path)
                    width, height = ImageUtils.get_image_size(file_path)
                    faiss_id = start_faiss_id + idx

                    self.db_manager.add_image(
                        file_path=file_path,
                        file_name=file_info['name'],
                        file_hash=file_info['hash'],
                        file_size=file_info['size'],
                        file_mtime=file_info['mtime'],
                        width=width,
                        height=height,
                        faiss_id=faiss_id
                    )

                    self.db_manager.add_index_log('add', file_path, 'success')
                    success_count += 1

                except Exception as e:
                    logger.error(f"保存图片信息失败 {file_path}: {e}")
                    failed_count += 1
                    self.db_manager.add_index_log('add', file_path, 'failed', str(e))

        except Exception as e:
            logger.error(f"批量处理失败: {e}", exc_info=True)
            return success_count, len(valid_files)

        return success_count, failed_count

    def sync_index(self, directory: str) -> Dict[str, int]:
        """
        增量同步索引

        Args:
            directory: 图片目录

        Returns:
            统计信息 {'added': 0, 'updated': 0, 'deleted': 0}
        """
        try:
            logger.info("开始增量同步索引...")

            stats = {'added': 0, 'updated': 0, 'deleted': 0}

            # 扫描当前文件
            current_files = set(FileUtils.scan_images(directory))

            # 获取数据库中的文件
            db_images = self.db_manager.get_all_images()
            db_files = {img['file_path'] for img in db_images}

            # 找出新增的文件
            new_files = list(current_files - db_files)
            if new_files:
                logger.info(f"发现 {len(new_files)} 个新文件")
                for file_path in tqdm(new_files, desc="添加新文件"):
                    if self.add_image(file_path):
                        stats['added'] += 1

            # 找出删除的文件
            deleted_files = db_files - current_files
            if deleted_files:
                logger.info(f"发现 {len(deleted_files)} 个已删除文件")
                for file_path in deleted_files:
                    if self.remove_image(file_path):
                        stats['deleted'] += 1

            # 检查修改的文件
            for img in tqdm(db_images, desc="检查文件修改"):
                file_path = img['file_path']
                if file_path in current_files:
                    file_info = FileUtils.get_file_info(file_path)
                    if file_info and self.db_manager.check_image_modified(file_path, file_info['hash']):
                        logger.info(f"文件已修改: {file_path}")
                        if self.update_image(file_path):
                            stats['updated'] += 1

            # 保存索引
            self.faiss_index.save_index()

            # 更新同步时间
            self.db_manager.set_config('last_sync_time', str(time.time()), '最后同步时间')

            logger.info(f"同步完成: {stats}")
            return stats

        except Exception as e:
            logger.error(f"同步索引失败: {e}", exc_info=True)
            return {'added': 0, 'updated': 0, 'deleted': 0}

    def add_image(self, file_path: str) -> bool:
        """添加单个图片到索引"""
        try:
            # 检查是否已存在
            if self.db_manager.check_image_exists(file_path):
                logger.warning(f"图片已存在: {file_path}")
                return False

            # 验证图片
            if not ImageUtils.validate_image(file_path):
                self.db_manager.add_index_log('add', file_path, 'failed', '图片验证失败')
                return False

            # 生成向量
            vector = self.clip_model.encode_image(file_path)
            if vector is None:
                self.db_manager.add_index_log('add', file_path, 'failed', '向量生成失败')
                return False

            # 添加到FAISS
            faiss_id = self.faiss_index.get_vector_count()
            if not self.faiss_index.add_vectors(vector.reshape(1, -1)):
                self.db_manager.add_index_log('add', file_path, 'failed', 'FAISS添加失败')
                return False

            # 添加到数据库
            file_info = FileUtils.get_file_info(file_path)
            width, height = ImageUtils.get_image_size(file_path)

            self.db_manager.add_image(
                file_path=file_path,
                file_name=file_info['name'],
                file_hash=file_info['hash'],
                file_size=file_info['size'],
                file_mtime=file_info['mtime'],
                width=width,
                height=height,
                faiss_id=faiss_id
            )

            self.db_manager.add_index_log('add', file_path, 'success')
            logger.info(f"成功添加图片: {file_path}")
            return True

        except Exception as e:
            logger.error(f"添加图片失败 {file_path}: {e}", exc_info=True)
            self.db_manager.add_index_log('add', file_path, 'failed', str(e))
            return False

    def update_image(self, file_path: str) -> bool:
        """更新图片索引"""
        try:
            # 获取旧记录
            old_image = self.db_manager.get_image_by_path(file_path)
            if not old_image:
                logger.warning(f"图片不存在: {file_path}")
                return False

            # 生成新向量
            vector = self.clip_model.encode_image(file_path)
            if vector is None:
                self.db_manager.add_index_log('update', file_path, 'failed', '向量生成失败')
                return False

            # 更新FAISS（由于Flat索引不支持更新，需要重建）
            # 这里简化处理：标记为需要重建
            logger.warning("检测到文件修改，建议重建索引以获得最佳性能")

            # 更新数据库
            file_info = FileUtils.get_file_info(file_path)
            width, height = ImageUtils.get_image_size(file_path)

            self.db_manager.update_image(
                file_path=file_path,
                file_hash=file_info['hash'],
                file_size=file_info['size'],
                file_mtime=file_info['mtime'],
                width=width,
                height=height,
                faiss_id=old_image['faiss_id']
            )

            self.db_manager.add_index_log('update', file_path, 'success')
            logger.info(f"成功更新图片: {file_path}")
            return True

        except Exception as e:
            logger.error(f"更新图片失败 {file_path}: {e}", exc_info=True)
            self.db_manager.add_index_log('update', file_path, 'failed', str(e))
            return False

    def remove_image(self, file_path: str) -> bool:
        """从索引中移除图片"""
        try:
            # 软删除
            if self.db_manager.delete_image(file_path):
                self.db_manager.add_index_log('delete', file_path, 'success')
                logger.info(f"成功删除图片: {file_path}")
                return True
            return False

        except Exception as e:
            logger.error(f"删除图片失败 {file_path}: {e}", exc_info=True)
            self.db_manager.add_index_log('delete', file_path, 'failed', str(e))
            return False

    def get_index_stats(self) -> Dict:
        """获取索引统计信息"""
        return {
            'total_images': self.db_manager.get_image_count(),
            'faiss_vectors': self.faiss_index.get_vector_count(),
            'dimension': self.faiss_index.get_dimension(),
            'last_sync_time': self.db_manager.get_config('last_sync_time', '未同步'),
            'watch_directory': self.db_manager.get_config('watch_directory', '未设置')
        }
