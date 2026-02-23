#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""搜索功能测试"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.services.search_service import SearchService
from src.database.db_manager import DatabaseManager

def test_search():
    """测试搜索功能"""
    print("=" * 50)
    print("Search Function Test")
    print("=" * 50)

    # 初始化
    search_service = SearchService()
    db_manager = DatabaseManager()

    # 检查数据库
    images = db_manager.get_all_images()
    print(f"\n[OK] Database images: {len(images)}")

    # 检查FAISS索引
    if search_service.faiss_index._index is None:
        print("[ERROR] FAISS index not loaded")
        return False
    print(f"[OK] FAISS index loaded: {search_service.faiss_index._index.ntotal} vectors")

    # 测试1: 纯语义搜索
    print("\n--- Test 1: Semantic Search ---")
    results = search_service.search_combined_optimized(
        query_text="风景",
        top_k=5
    )
    print(f"Results: {len(results)}")
    if results:
        print(f"Top similarity: {results[0]['similarity']:.3f}")

    # 测试2: 属性过滤
    print("\n--- Test 2: File Name Filter ---")
    results = search_service.search_combined_optimized(
        file_name="IMG",
        top_k=5
    )
    print(f"Results: {len(results)}")

    # 测试3: 组合搜索
    print("\n--- Test 3: Combined Search ---")
    results = search_service.search_combined_optimized(
        query_text="照片",
        min_width=800,
        top_k=5
    )
    print(f"Results: {len(results)}")

    print("\n" + "=" * 50)
    print("[OK] All tests completed")
    print("=" * 50)
    return True

if __name__ == "__main__":
    test_search()
