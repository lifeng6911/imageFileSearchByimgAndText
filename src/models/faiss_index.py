"""
FAISS索引管理模块
"""
import faiss
import numpy as np
from typing import List, Tuple, Optional
from pathlib import Path
from src.config import config
from src.utils.logger import logger


class FAISSIndex:
    """FAISS索引管理类（单例模式）"""

    _instance = None
    _index = None
    _dimension = None
    _id_map = None  # FAISS ID到数据库ID的映射

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._index is None:
            self._id_map = {}

    def create_index(self, dimension: int):
        """
        创建新的FAISS索引

        Args:
            dimension: 向量维度
        """
        try:
            self._dimension = dimension
            index_type = config.get('faiss.index_type', 'Flat')
            metric = config.get('faiss.metric', 'IP')

            logger.info(f"创建FAISS索引: 类型={index_type}, 度量={metric}, 维度={dimension}")

            # 创建索引
            if index_type == 'Flat':
                if metric == 'IP':  # 内积（适合归一化向量）
                    self._index = faiss.IndexFlatIP(dimension)
                else:  # L2距离
                    self._index = faiss.IndexFlatL2(dimension)
            else:
                # 可以扩展其他索引类型
                logger.warning(f"不支持的索引类型: {index_type}，使用默认Flat索引")
                self._index = faiss.IndexFlatIP(dimension)

            logger.info("FAISS索引创建成功")

        except Exception as e:
            logger.error(f"创建FAISS索引失败: {e}", exc_info=True)
            raise

    def add_vectors(self, vectors: np.ndarray, ids: List[int] = None) -> bool:
        """
        添加向量到索引

        Args:
            vectors: 向量数组 (N, D)
            ids: 对应的ID列表

        Returns:
            是否成功
        """
        try:
            if self._index is None:
                logger.error("索引未初始化")
                return False

            # 确保向量是float32类型
            if vectors.dtype != np.float32:
                vectors = vectors.astype('float32')

            # 确保向量维度正确
            if vectors.shape[1] != self._dimension:
                logger.error(f"向量维度不匹配: 期望{self._dimension}, 实际{vectors.shape[1]}")
                return False

            # 获取当前索引大小（作为FAISS ID）
            start_faiss_id = self._index.ntotal

            # 添加向量
            self._index.add(vectors)

            # 更新ID映射
            if ids is not None:
                for i, db_id in enumerate(ids):
                    faiss_id = start_faiss_id + i
                    self._id_map[faiss_id] = db_id

            logger.info(f"成功添加 {len(vectors)} 个向量到索引")
            return True

        except Exception as e:
            logger.error(f"添加向量失败: {e}", exc_info=True)
            return False

    def search(self, query_vector: np.ndarray, top_k: int = 20) -> Tuple[np.ndarray, np.ndarray]:
        """
        搜索最相似的向量

        Args:
            query_vector: 查询向量 (D,) 或 (1, D)
            top_k: 返回结果数量

        Returns:
            (distances, indices) - 距离和索引数组
        """
        try:
            if self._index is None:
                logger.error("索引未初始化")
                return None, None

            # 确保查询向量是正确的形状
            if query_vector.ndim == 1:
                query_vector = query_vector.reshape(1, -1)

            # 确保是float32类型
            if query_vector.dtype != np.float32:
                query_vector = query_vector.astype('float32')

            # 搜索
            distances, indices = self._index.search(query_vector, top_k)

            return distances[0], indices[0]

        except Exception as e:
            logger.error(f"搜索失败: {e}", exc_info=True)
            return None, None

    def remove_vectors(self, faiss_ids: List[int]) -> bool:
        """
        从索引中移除向量（注意：Flat索引不支持删除，需要重建）

        Args:
            faiss_ids: FAISS ID列表

        Returns:
            是否成功
        """
        try:
            # Flat索引不支持删除，需要重建索引
            logger.warning("Flat索引不支持删除操作，需要重建索引")
            return False

        except Exception as e:
            logger.error(f"移除向量失败: {e}", exc_info=True)
            return False

    def save_index(self, file_path: str = None) -> bool:
        """
        保存索引到文件

        Args:
            file_path: 保存路径

        Returns:
            是否成功
        """
        try:
            if self._index is None:
                logger.error("索引未初始化")
                return False

            if file_path is None:
                file_path = config.get_index_dir() / "faiss.index"
            else:
                file_path = Path(file_path)

            # 保存索引
            faiss.write_index(self._index, str(file_path))

            # 保存ID映射
            map_file = file_path.parent / "id_map.npy"
            np.save(str(map_file), self._id_map)

            logger.info(f"索引已保存到: {file_path}")
            return True

        except Exception as e:
            logger.error(f"保存索引失败: {e}", exc_info=True)
            return False

    def load_index(self, file_path: str = None) -> bool:
        """
        从文件加载索引

        Args:
            file_path: 索引文件路径

        Returns:
            是否成功
        """
        try:
            if file_path is None:
                file_path = config.get_index_dir() / "faiss.index"
            else:
                file_path = Path(file_path)

            if not file_path.exists():
                logger.warning(f"索引文件不存在: {file_path}")
                return False

            # 加载索引
            self._index = faiss.read_index(str(file_path))
            self._dimension = self._index.d

            # 加载ID映射
            map_file = file_path.parent / "id_map.npy"
            if map_file.exists():
                self._id_map = np.load(str(map_file), allow_pickle=True).item()
            else:
                self._id_map = {}

            logger.info(f"索引已加载: {file_path}, 向量数量: {self._index.ntotal}")
            return True

        except Exception as e:
            logger.error(f"加载索引失败: {e}", exc_info=True)
            return False

    def rebuild_index(self, vectors: np.ndarray, ids: List[int] = None) -> bool:
        """
        重建索引（用于删除操作后）

        Args:
            vectors: 所有向量
            ids: 对应的ID列表

        Returns:
            是否成功
        """
        try:
            if vectors is None or len(vectors) == 0:
                logger.warning("没有向量可以重建索引")
                return False

            # 创建新索引
            self.create_index(vectors.shape[1])

            # 添加所有向量
            return self.add_vectors(vectors, ids)

        except Exception as e:
            logger.error(f"重建索引失败: {e}", exc_info=True)
            return False

    def get_vector_count(self) -> int:
        """获取索引中的向量数量"""
        if self._index is None:
            return 0
        return self._index.ntotal

    def get_dimension(self) -> int:
        """获取向量维度"""
        return self._dimension

    def is_initialized(self) -> bool:
        """检查索引是否已初始化"""
        return self._index is not None

    def clear(self):
        """清空索引"""
        self._index = None
        self._id_map = {}
        logger.info("索引已清空")

    def get_vector_by_id(self, faiss_id: int) -> Optional[np.ndarray]:
        """
        根据FAISS ID获取向量（方案A优化）

        Args:
            faiss_id: FAISS索引ID

        Returns:
            向量数组或None
        """
        try:
            if self._index is None:
                logger.error("索引未初始化")
                return None

            if faiss_id < 0 or faiss_id >= self._index.ntotal:
                logger.error(f"无效的FAISS ID: {faiss_id}")
                return None

            # 从IndexFlat中重建向量
            # IndexFlat存储所有向量，可以直接访问
            vector = self._index.reconstruct(int(faiss_id))
            return vector

        except Exception as e:
            logger.error(f"获取向量失败 (ID={faiss_id}): {e}", exc_info=True)
            return None
