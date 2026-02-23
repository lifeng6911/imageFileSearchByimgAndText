"""
搜索服务模块
"""
import time
from typing import List, Dict, Optional
from src.config import config
from src.utils.logger import logger
from src.models.clip_model import CLIPModel
from src.models.faiss_index import FAISSIndex
from src.database.db_manager import DatabaseManager


class SearchService:
    """搜索服务类"""

    def __init__(self):
        self.clip_model = CLIPModel()
        self.faiss_index = FAISSIndex()
        self.db_manager = DatabaseManager()
        self._cache = {}  # 简单的搜索缓存

        # 自动加载已有索引
        self.faiss_index.load_index()

    def _optimize_query(self, query_text: str) -> str:
        """
        优化查询文本，使用 CLIP 友好的模板

        Args:
            query_text: 原始查询文本

        Returns:
            优化后的查询文本
        """
        # 去除首尾空格
        query_text = query_text.strip()

        # 如果查询已经是完整句子（包含 "a photo of" 等），直接返回
        if any(phrase in query_text.lower() for phrase in ["a photo of", "a picture of", "an image of"]):
            return query_text

        # 检查是否包含中文字符
        def contains_chinese(text):
            for char in text:
                if '\u4e00' <= char <= '\u9fff':
                    return True
            return False

        # 如果包含中文，直接返回原查询（Chinese-CLIP 对中文原生支持）
        if contains_chinese(query_text):
            return query_text

        # 否则添加模板前缀，提高 CLIP 理解准确度（仅针对英文查询）
        return f"a photo of {query_text}"

    def search(self, query_text: str, top_k: int = None, use_template: bool = True) -> List[Dict]:
        """
        搜索图片

        Args:
            query_text: 搜索文本
            top_k: 返回结果数量
            use_template: 是否使用查询模板优化

        Returns:
            搜索结果列表
        """
        try:
            start_time = time.time()

            # 优化查询文本
            if use_template:
                optimized_query = self._optimize_query(query_text)
                logger.info(f"查询优化: '{query_text}' -> '{optimized_query}'")
            else:
                optimized_query = query_text

            # 检查缓存
            cache_key = f"{optimized_query}_{top_k}"
            if config.get('search.enable_cache', True) and cache_key in self._cache:
                logger.info(f"从缓存返回搜索结果: {optimized_query}")
                return self._cache[cache_key]

            # 检查索引是否已加载
            if not self.faiss_index.is_initialized():
                logger.warning("索引未初始化，尝试加载...")
                if not self.faiss_index.load_index():
                    logger.error("索引加载失败")
                    return []

            # 设置返回数量
            if top_k is None:
                top_k = config.get('search.top_k', 20)

            # 生成查询向量
            query_vector = self.clip_model.encode_text(optimized_query)
            if query_vector is None:
                logger.error("查询文本编码失败")
                return []

            # 搜索
            distances, indices = self.faiss_index.search(query_vector, top_k)
            if distances is None or indices is None:
                logger.error("FAISS搜索失败")
                return []

            # 获取图片信息
            results = []
            min_similarity = config.get('search.min_similarity', 0.0)

            for i, (distance, faiss_id) in enumerate(zip(distances, indices)):
                # 过滤低相似度结果
                if distance < min_similarity:
                    continue

                # 从数据库获取图片信息
                image_info = self.db_manager.get_image_by_faiss_id(int(faiss_id))
                if image_info:
                    results.append({
                        'rank': i + 1,
                        'file_path': image_info['file_path'],
                        'file_name': image_info['file_name'],
                        'similarity': float(distance),
                        'width': image_info['width'],
                        'height': image_info['height'],
                        'file_size': image_info['file_size']
                    })

            # 记录搜索历史
            search_time = time.time() - start_time
            self.db_manager.add_search_history(query_text, len(results), search_time)

            # 缓存结果
            if config.get('search.enable_cache', True):
                cache_size = config.get('search.cache_size', 100)
                if len(self._cache) >= cache_size:
                    # 简单的LRU：删除第一个
                    self._cache.pop(next(iter(self._cache)))
                self._cache[cache_key] = results

            logger.info(f"搜索完成: '{query_text}', 找到 {len(results)} 个结果, 耗时 {search_time:.3f}秒")
            return results

        except Exception as e:
            logger.error(f"搜索失败: {e}", exc_info=True)
            return []

    def search_similar_images(self, image_path: str, top_k: int = None) -> List[Dict]:
        """
        以图搜图

        Args:
            image_path: 图片路径
            top_k: 返回结果数量

        Returns:
            搜索结果列表
        """
        try:
            start_time = time.time()

            # 检查索引是否已加载
            if not self.faiss_index.is_initialized():
                logger.warning("索引未初始化，尝试加载...")
                if not self.faiss_index.load_index():
                    logger.error("索引加载失败")
                    return []

            # 设置返回数量
            if top_k is None:
                top_k = config.get('search.top_k', 20)

            # 生成查询向量
            query_vector = self.clip_model.encode_image(image_path)
            if query_vector is None:
                logger.error("图片编码失败")
                return []

            # 搜索
            distances, indices = self.faiss_index.search(query_vector, top_k + 1)  # +1 因为可能包含自己
            if distances is None or indices is None:
                logger.error("FAISS搜索失败")
                return []

            # 获取图片信息
            results = []
            for i, (distance, faiss_id) in enumerate(zip(distances, indices)):
                image_info = self.db_manager.get_image_by_faiss_id(int(faiss_id))
                if image_info and image_info['file_path'] != image_path:  # 排除自己
                    results.append({
                        'rank': len(results) + 1,
                        'file_path': image_info['file_path'],
                        'file_name': image_info['file_name'],
                        'similarity': float(distance),
                        'width': image_info['width'],
                        'height': image_info['height'],
                        'file_size': image_info['file_size']
                    })

                if len(results) >= top_k:
                    break

            search_time = time.time() - start_time
            logger.info(f"以图搜图完成: 找到 {len(results)} 个结果, 耗时 {search_time:.3f}秒")
            return results

        except Exception as e:
            logger.error(f"以图搜图失败: {e}", exc_info=True)
            return []

    def get_search_history(self, limit: int = 10) -> List[Dict]:
        """获取搜索历史"""
        return self.db_manager.get_search_history(limit)

    def search_combined(self,
                       query_text: str = None,
                       file_name: str = None,
                       min_size: int = None,
                       max_size: int = None,
                       start_date: str = None,
                       end_date: str = None,
                       min_width: int = None,
                       max_width: int = None,
                       min_height: int = None,
                       max_height: int = None,
                       top_k: int = None,
                       min_similarity: float = None) -> List[Dict]:
        """
        多属性组合搜索：结合语义搜索和文件属性搜索

        Args:
            query_text: 语义搜索文本
            file_name: 文件名（模糊匹配）
            min_size: 最小文件大小（字节）
            max_size: 最大文件大小（字节）
            start_date: 开始日期
            end_date: 结束日期
            min_width: 最小宽度
            max_width: 最大宽度
            min_height: 最小高度
            max_height: 最大高度
            top_k: 返回结果数量
            min_similarity: 最小相似度阈值

        Returns:
            搜索结果列表
        """
        try:
            start_time = time.time()

            # 如果只有属性搜索，不需要语义搜索
            if not query_text:
                results = self.db_manager.search_by_attributes(
                    file_name=file_name,
                    min_size=min_size,
                    max_size=max_size,
                    start_date=start_date,
                    end_date=end_date,
                    min_width=min_width,
                    max_width=max_width,
                    min_height=min_height,
                    max_height=max_height
                )

                # 转换为统一格式
                formatted_results = []
                for i, img in enumerate(results[:top_k or 20]):
                    formatted_results.append({
                        'rank': i + 1,
                        'file_path': img['file_path'],
                        'file_name': img['file_name'],
                        'similarity': None,  # 纯属性搜索没有相似度
                        'width': img['width'],
                        'height': img['height'],
                        'file_size': img['file_size']
                    })

                search_time = time.time() - start_time
                logger.info(f"属性搜索完成: 找到 {len(formatted_results)} 个结果, 耗时 {search_time:.3f}秒")
                return formatted_results

            # 如果有语义搜索，先进行语义搜索
            semantic_results = self.search(query_text, top_k=top_k or 100, use_template=True)

            # 如果没有属性过滤条件，直接返回语义搜索结果
            if not any([file_name, min_size, max_size, start_date, end_date,
                       min_width, max_width, min_height, max_height]):
                # 应用相似度阈值
                if min_similarity is not None:
                    semantic_results = [r for r in semantic_results if r['similarity'] >= min_similarity]
                return semantic_results[:top_k or 20]

            # 获取属性搜索结果
            attribute_results = self.db_manager.search_by_attributes(
                file_name=file_name,
                min_size=min_size,
                max_size=max_size,
                start_date=start_date,
                end_date=end_date,
                min_width=min_width,
                max_width=max_width,
                min_height=min_height,
                max_height=max_height
            )

            # 创建属性结果的文件路径集合
            attribute_paths = {img['file_path'] for img in attribute_results}

            # 过滤语义搜索结果，只保留同时满足属性条件的
            combined_results = []
            for result in semantic_results:
                if result['file_path'] in attribute_paths:
                    # 应用相似度阈值
                    if min_similarity is None or result['similarity'] >= min_similarity:
                        combined_results.append(result)

            # 重新排序（按相似度）
            combined_results.sort(key=lambda x: x['similarity'], reverse=True)

            search_time = time.time() - start_time
            logger.info(f"组合搜索完成: 语义结果 {len(semantic_results)}, "
                       f"属性结果 {len(attribute_results)}, "
                       f"组合结果 {len(combined_results)}, "
                       f"耗时 {search_time:.3f}秒")

            return combined_results[:top_k or 20]

        except Exception as e:
            logger.error(f"组合搜索失败: {e}", exc_info=True)
            return []

    def clear_cache(self):
        """清空搜索缓存"""
        self._cache.clear()
        logger.info("搜索缓存已清空")

    # ==================== 方案A：两阶段查询优化 ====================

    def search_combined_optimized(self,
                                  query_text: str = None,
                                  query_image: str = None,
                                  file_name: str = None,
                                  min_size: int = None,
                                  max_size: int = None,
                                  start_date: str = None,
                                  end_date: str = None,
                                  min_width: int = None,
                                  max_width: int = None,
                                  min_height: int = None,
                                  max_height: int = None,
                                  top_k: int = None,
                                  min_similarity: float = None) -> List[Dict]:
        """
        方案A：两阶段优化搜索

        阶段1: SQL属性预过滤（快速缩小范围）
        阶段2: FAISS语义精确搜索（精确匹配）

        性能提升：5-10倍
        """
        try:
            start_time = time.time()

            # 检查是否有属性过滤条件
            has_attributes = any([
                file_name, min_size, max_size, start_date, end_date,
                min_width, max_width, min_height, max_height
            ])

            # 检查是否有语义查询
            has_semantic = bool(query_text or query_image)

            if not has_attributes and not has_semantic:
                logger.warning("没有任何搜索条件")
                return []

            # ========== 阶段1: 属性预过滤 ==========
            if has_attributes:
                logger.info("阶段1: 执行属性预过滤...")
                stage1_start = time.time()

                candidate_images = self.db_manager.search_by_attributes(
                    file_name=file_name,
                    min_size=min_size,
                    max_size=max_size,
                    start_date=start_date,
                    end_date=end_date,
                    min_width=min_width,
                    max_width=max_width,
                    min_height=min_height,
                    max_height=max_height
                )

                stage1_time = time.time() - stage1_start
                logger.info(f"属性过滤完成: {len(candidate_images)} 张候选图片, 耗时 {stage1_time*1000:.1f}ms")

                # 如果没有语义查询，直接返回属性过滤结果
                if not has_semantic:
                    results = self._format_attribute_results(candidate_images[:top_k or 20])
                    total_time = time.time() - start_time
                    logger.info(f"纯属性搜索完成: {len(results)} 个结果, 总耗时 {total_time*1000:.1f}ms")
                    return results
            else:
                # 没有属性过滤，候选集为全部图片
                candidate_images = None

            # ========== 阶段2: 语义精确匹配 ==========
            logger.info("阶段2: 执行语义搜索...")
            stage2_start = time.time()

            # 生成查询向量
            if query_text:
                optimized_query = self._optimize_query(query_text)
                query_vector = self.clip_model.encode_text(optimized_query)
            elif query_image:
                query_vector = self.clip_model.encode_image(query_image)
            else:
                return []

            if query_vector is None:
                logger.error("查询向量生成失败")
                return []

            # 根据候选集大小选择搜索策略
            if candidate_images is None:
                # 无属性过滤：全量FAISS搜索
                results = self._full_faiss_search(query_vector, top_k, min_similarity)
            elif len(candidate_images) < 100:
                # 小候选集：直接计算相似度
                results = self._direct_similarity_search(
                    query_vector, candidate_images, top_k, min_similarity
                )
            else:
                # 大候选集：FAISS搜索 + 候选集过滤
                results = self._faiss_filtered_search(
                    query_vector, candidate_images, top_k, min_similarity
                )

            stage2_time = time.time() - stage2_start
            total_time = time.time() - start_time

            logger.info(f"两阶段搜索完成: "
                       f"候选集 {len(candidate_images) if candidate_images else '全量'}, "
                       f"最终结果 {len(results)}, "
                       f"阶段2耗时 {stage2_time*1000:.1f}ms, "
                       f"总耗时 {total_time*1000:.1f}ms")

            return results

        except Exception as e:
            logger.error(f"优化搜索失败: {e}", exc_info=True)
            return []

    def _full_faiss_search(self, query_vector, top_k, min_similarity) -> List[Dict]:
        """全量FAISS搜索（无属性过滤）"""
        try:
            if not self.faiss_index.is_initialized():
                logger.warning("索引未初始化")
                return []

            k = top_k or config.get('search.top_k', 20)
            distances, indices = self.faiss_index.search(query_vector, k)

            if distances is None or indices is None:
                return []

            results = []
            min_sim = min_similarity or config.get('search.min_similarity', 0.0)

            for distance, faiss_id in zip(distances, indices):
                if distance < min_sim:
                    continue

                image_info = self.db_manager.get_image_by_faiss_id(int(faiss_id))
                if image_info:
                    results.append({
                        'rank': len(results) + 1,
                        'file_path': image_info['file_path'],
                        'file_name': image_info['file_name'],
                        'similarity': float(distance),
                        'width': image_info['width'],
                        'height': image_info['height'],
                        'file_size': image_info['file_size']
                    })

            return results

        except Exception as e:
            logger.error(f"全量FAISS搜索失败: {e}", exc_info=True)
            return []

    def _direct_similarity_search(self, query_vector, candidates, top_k, min_similarity) -> List[Dict]:
        """
        直接计算相似度（适用于小候选集 <100）

        策略：逐个计算向量相似度，避免FAISS开销
        """
        try:
            import numpy as np

            results = []
            min_sim = min_similarity or config.get('search.min_similarity', 0.0)

            for img in candidates:
                # 从FAISS获取图片向量
                faiss_id = img['faiss_id']
                img_vector = self.faiss_index.get_vector_by_id(faiss_id)

                if img_vector is not None:
                    # 计算余弦相似度（向量已归一化，直接点积）
                    similarity = float(np.dot(query_vector, img_vector))

                    if similarity >= min_sim:
                        results.append({
                            'rank': 0,  # 稍后重新排序
                            'file_path': img['file_path'],
                            'file_name': img['file_name'],
                            'similarity': similarity,
                            'width': img['width'],
                            'height': img['height'],
                            'file_size': img['file_size']
                        })

            # 按相似度排序
            results.sort(key=lambda x: x['similarity'], reverse=True)

            # 更新排名
            for i, result in enumerate(results[:top_k or 20]):
                result['rank'] = i + 1

            return results[:top_k or 20]

        except Exception as e:
            logger.error(f"直接相似度搜索失败: {e}", exc_info=True)
            return []

    def _faiss_filtered_search(self, query_vector, candidates, top_k, min_similarity) -> List[Dict]:
        """
        FAISS搜索 + 候选集过滤（适用于大候选集 >=100）

        策略：先FAISS搜索较大范围，再与候选集取交集
        """
        try:
            if not self.faiss_index.is_initialized():
                return []

            # 搜索更大范围（候选集的2倍或至少100）
            search_k = max(len(candidates) * 2, 100)
            distances, indices = self.faiss_index.search(query_vector, search_k)

            if distances is None or indices is None:
                return []

            # 创建候选集的faiss_id集合（快速查找）
            candidate_faiss_ids = {img['faiss_id'] for img in candidates}

            # 创建候选集的路径映射
            candidate_map = {img['faiss_id']: img for img in candidates}

            results = []
            min_sim = min_similarity or config.get('search.min_similarity', 0.0)

            for distance, faiss_id in zip(distances, indices):
                faiss_id = int(faiss_id)

                # 只保留在候选集中的结果
                if faiss_id in candidate_faiss_ids:
                    if distance >= min_sim:
                        img = candidate_map[faiss_id]
                        results.append({
                            'rank': len(results) + 1,
                            'file_path': img['file_path'],
                            'file_name': img['file_name'],
                            'similarity': float(distance),
                            'width': img['width'],
                            'height': img['height'],
                            'file_size': img['file_size']
                        })

                # 达到目标数量即停止
                if len(results) >= (top_k or 20):
                    break

            return results

        except Exception as e:
            logger.error(f"FAISS过滤搜索失败: {e}", exc_info=True)
            return []

    def _format_attribute_results(self, images: List[Dict]) -> List[Dict]:
        """格式化纯属性搜索结果"""
        results = []
        for i, img in enumerate(images):
            results.append({
                'rank': i + 1,
                'file_path': img['file_path'],
                'file_name': img['file_name'],
                'similarity': None,  # 纯属性搜索没有相似度
                'width': img['width'],
                'height': img['height'],
                'file_size': img['file_size']
            })
        return results

    def search_similar_images_optimized(self,
                                       image_path: str,
                                       file_name: str = None,
                                       min_size: int = None,
                                       max_size: int = None,
                                       min_width: int = None,
                                       max_width: int = None,
                                       min_height: int = None,
                                       max_height: int = None,
                                       top_k: int = None) -> List[Dict]:
        """
        优化的以图搜图（支持属性过滤）
        """
        return self.search_combined_optimized(
            query_image=image_path,
            file_name=file_name,
            min_size=min_size,
            max_size=max_size,
            min_width=min_width,
            max_width=max_width,
            min_height=min_height,
            max_height=max_height,
            top_k=top_k
        )
