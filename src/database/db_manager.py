"""
数据库管理模块
"""
import sqlite3
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path
from src.config import config
from src.utils.logger import logger


class DatabaseManager:
    """数据库管理类（单例模式）"""

    _instance = None
    _connection = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._connection is None:
            self.connect()
            self.init_database()

    def connect(self):
        """连接数据库"""
        db_file = config.get_index_dir() / "metadata.db"
        try:
            self._connection = sqlite3.connect(str(db_file), check_same_thread=False)
            self._connection.row_factory = sqlite3.Row
            logger.info(f"数据库连接成功: {db_file}")
        except Exception as e:
            logger.error(f"数据库连接失败: {e}", exc_info=True)
            raise

    def init_database(self):
        """初始化数据库表结构"""
        try:
            cursor = self._connection.cursor()

            # 创建图片信息表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS images (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    file_name TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    file_mtime REAL NOT NULL,
                    width INTEGER,
                    height INTEGER,
                    faiss_id INTEGER NOT NULL,
                    embedding_vector BLOB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_deleted INTEGER DEFAULT 0
                )
            """)

            # 创建基础索引
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_path ON images(file_path)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_hash ON images(file_hash)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_faiss_id ON images(faiss_id)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_is_deleted ON images(is_deleted)")

            # 方案A优化：创建属性查询索引
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_name ON images(file_name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_size ON images(file_size)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_file_mtime ON images(file_mtime)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_width ON images(width)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_height ON images(height)")

            # 方案A优化：创建复合索引（用于组合查询）
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_size_date ON images(file_size, file_mtime)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_dimensions ON images(width, height)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_deleted_mtime ON images(is_deleted, file_mtime)")

            # 创建搜索历史表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS search_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_text TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    search_time REAL NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_created_at ON search_history(created_at)")

            # 创建系统配置表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    description TEXT,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # 创建索引操作日志表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS index_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    operation TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("CREATE INDEX IF NOT EXISTS idx_operation ON index_log(operation)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_created_at_log ON index_log(created_at)")

            self._connection.commit()
            logger.info("数据库表初始化成功")

        except Exception as e:
            logger.error(f"数据库初始化失败: {e}", exc_info=True)
            raise

    # ==================== 图片信息操作 ====================

    def add_image(self, file_path: str, file_name: str, file_hash: str,
                  file_size: int, file_mtime: float, width: int, height: int,
                  faiss_id: int, embedding_vector: bytes = None) -> int:
        """添加图片记录"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                INSERT INTO images (file_path, file_name, file_hash, file_size,
                                    file_mtime, width, height, faiss_id, embedding_vector)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (file_path, file_name, file_hash, file_size, file_mtime,
                  width, height, faiss_id, embedding_vector))
            self._connection.commit()
            return cursor.lastrowid
        except sqlite3.IntegrityError:
            logger.warning(f"图片已存在: {file_path}")
            return -1
        except Exception as e:
            logger.error(f"添加图片记录失败: {e}", exc_info=True)
            return -1

    def update_image(self, file_path: str, file_hash: str, file_size: int,
                     file_mtime: float, width: int, height: int,
                     faiss_id: int, embedding_vector: bytes = None) -> bool:
        """更新图片记录"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                UPDATE images
                SET file_hash = ?, file_size = ?, file_mtime = ?,
                    width = ?, height = ?, faiss_id = ?, embedding_vector = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE file_path = ?
            """, (file_hash, file_size, file_mtime, width, height,
                  faiss_id, embedding_vector, file_path))
            self._connection.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"更新图片记录失败: {e}", exc_info=True)
            return False

    def delete_image(self, file_path: str) -> bool:
        """删除图片记录（软删除）"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                UPDATE images
                SET is_deleted = 1, updated_at = CURRENT_TIMESTAMP
                WHERE file_path = ?
            """, (file_path,))
            self._connection.commit()
            return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"删除图片记录失败: {e}", exc_info=True)
            return False

    def get_image_by_path(self, file_path: str) -> Optional[Dict]:
        """根据路径获取图片信息"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT * FROM images WHERE file_path = ? AND is_deleted = 0
            """, (file_path,))
            row = cursor.fetchone()
            return dict(row) if row else None
        except Exception as e:
            logger.error(f"查询图片失败: {e}", exc_info=True)
            return None

    def get_image_by_faiss_id(self, faiss_id: int) -> Optional[Dict]:
        """根据FAISS ID获取图片信息"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT * FROM images WHERE faiss_id = ? AND is_deleted = 0
            """, (faiss_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
        except Exception as e:
            logger.error(f"查询图片失败: {e}", exc_info=True)
            return None

    def get_all_images(self) -> List[Dict]:
        """获取所有图片记录"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT * FROM images WHERE is_deleted = 0 ORDER BY created_at DESC
            """)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"查询所有图片失败: {e}", exc_info=True)
            return []

    def get_image_count(self) -> int:
        """获取图片总数"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("SELECT COUNT(*) FROM images WHERE is_deleted = 0")
            return cursor.fetchone()[0]
        except Exception as e:
            logger.error(f"查询图片数量失败: {e}", exc_info=True)
            return 0

    def check_image_exists(self, file_path: str) -> bool:
        """检查图片是否存在"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT COUNT(*) FROM images WHERE file_path = ? AND is_deleted = 0
            """, (file_path,))
            return cursor.fetchone()[0] > 0
        except Exception as e:
            logger.error(f"检查图片存在性失败: {e}", exc_info=True)
            return False

    def check_image_modified(self, file_path: str, file_hash: str) -> bool:
        """检查图片是否被修改（通过哈希值）"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT file_hash FROM images WHERE file_path = ? AND is_deleted = 0
            """, (file_path,))
            row = cursor.fetchone()
            if row:
                return row[0] != file_hash
            return False
        except Exception as e:
            logger.error(f"检查图片修改状态失败: {e}", exc_info=True)
            return False

    # ==================== 搜索历史操作 ====================

    def add_search_history(self, query_text: str, result_count: int, search_time: float):
        """添加搜索历史"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                INSERT INTO search_history (query_text, result_count, search_time)
                VALUES (?, ?, ?)
            """, (query_text, result_count, search_time))
            self._connection.commit()
        except Exception as e:
            logger.error(f"添加搜索历史失败: {e}", exc_info=True)

    def get_search_history(self, limit: int = 10) -> List[Dict]:
        """获取搜索历史"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT * FROM search_history
                ORDER BY created_at DESC LIMIT ?
            """, (limit,))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"查询搜索历史失败: {e}", exc_info=True)
            return []

    # ==================== 系统配置操作 ====================

    def set_config(self, key: str, value: str, description: str = None):
        """设置系统配置"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO system_config (key, value, description, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
            """, (key, value, description))
            self._connection.commit()
        except Exception as e:
            logger.error(f"设置系统配置失败: {e}", exc_info=True)

    def get_config(self, key: str, default: str = None) -> Optional[str]:
        """获取系统配置"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("SELECT value FROM system_config WHERE key = ?", (key,))
            row = cursor.fetchone()
            return row[0] if row else default
        except Exception as e:
            logger.error(f"查询系统配置失败: {e}", exc_info=True)
            return default

    # ==================== 索引日志操作 ====================

    def add_index_log(self, operation: str, file_path: str, status: str, error_message: str = None):
        """添加索引操作日志"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                INSERT INTO index_log (operation, file_path, status, error_message)
                VALUES (?, ?, ?, ?)
            """, (operation, file_path, status, error_message))
            self._connection.commit()
        except Exception as e:
            logger.error(f"添加索引日志失败: {e}", exc_info=True)

    def get_index_logs(self, limit: int = 100) -> List[Dict]:
        """获取索引日志"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("""
                SELECT * FROM index_log
                ORDER BY created_at DESC LIMIT ?
            """, (limit,))
            rows = cursor.fetchall()
            return [dict(row) for row in rows]
        except Exception as e:
            logger.error(f"查询索引日志失败: {e}", exc_info=True)
            return []

    # ==================== 文件属性搜索 ====================

    def search_by_attributes(self,
                            file_name: str = None,
                            min_size: int = None,
                            max_size: int = None,
                            start_date: str = None,
                            end_date: str = None,
                            min_width: int = None,
                            max_width: int = None,
                            min_height: int = None,
                            max_height: int = None) -> List[Dict]:
        """
        根据文件属性搜索图片

        Args:
            file_name: 文件名（支持模糊匹配）
            min_size: 最小文件大小（字节）
            max_size: 最大文件大小（字节）
            start_date: 开始日期（文件修改时间）
            end_date: 结束日期（文件修改时间）
            min_width: 最小宽度
            max_width: 最大宽度
            min_height: 最小高度
            max_height: 最大高度

        Returns:
            符合条件的图片列表
        """
        try:
            cursor = self._connection.cursor()

            # 构建查询条件
            conditions = ["is_deleted = 0"]
            params = []

            if file_name:
                conditions.append("file_name LIKE ?")
                params.append(f"%{file_name}%")

            if min_size is not None:
                conditions.append("file_size >= ?")
                params.append(min_size)

            if max_size is not None:
                conditions.append("file_size <= ?")
                params.append(max_size)

            if start_date:
                conditions.append("datetime(file_mtime, 'unixepoch') >= ?")
                params.append(start_date)

            if end_date:
                conditions.append("datetime(file_mtime, 'unixepoch') <= ?")
                params.append(end_date)

            if min_width is not None:
                conditions.append("width >= ?")
                params.append(min_width)

            if max_width is not None:
                conditions.append("width <= ?")
                params.append(max_width)

            if min_height is not None:
                conditions.append("height >= ?")
                params.append(min_height)

            if max_height is not None:
                conditions.append("height <= ?")
                params.append(max_height)

            # 构建完整查询
            query = f"""
                SELECT * FROM images
                WHERE {' AND '.join(conditions)}
                ORDER BY file_mtime DESC
            """

            cursor.execute(query, params)
            rows = cursor.fetchall()
            return [dict(row) for row in rows]

        except Exception as e:
            logger.error(f"属性搜索失败: {e}", exc_info=True)
            return []

    # ==================== 其他操作 ====================

    def clear_deleted_images(self):
        """清理已删除的图片记录"""
        try:
            cursor = self._connection.cursor()
            cursor.execute("DELETE FROM images WHERE is_deleted = 1")
            self._connection.commit()
            logger.info(f"清理了 {cursor.rowcount} 条已删除记录")
        except Exception as e:
            logger.error(f"清理已删除记录失败: {e}", exc_info=True)

    def close(self):
        """关闭数据库连接"""
        if self._connection:
            self._connection.close()
            logger.info("数据库连接已关闭")
