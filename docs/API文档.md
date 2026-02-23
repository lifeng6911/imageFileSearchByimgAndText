# API 使用文档

## 📚 方案A优化API

### 核心搜索API

#### 1. `search_combined_optimized()` - 两阶段优化搜索

**功能：** 结合属性过滤和语义搜索的两阶段优化查询

**性能：** 比原版提升 5-10 倍

```python
from src.services.search_service import SearchService

search_service = SearchService()

results = search_service.search_combined_optimized(
    query_text: str = None,           # 语义查询文本（中英文）
    query_image: str = None,          # 查询图片路径
    file_name: str = None,            # 文件名过滤（模糊匹配）
    min_size: int = None,             # 最小文件大小（字节）
    max_size: int = None,             # 最大文件大小（字节）
    start_date: str = None,           # 开始日期 "YYYY-MM-DD"
    end_date: str = None,             # 结束日期 "YYYY-MM-DD"
    min_width: int = None,            # 最小宽度（像素）
    max_width: int = None,            # 最大宽度（像素）
    min_height: int = None,           # 最小高度（像素）
    max_height: int = None,           # 最大高度（像素）
    top_k: int = None,                # 返回结果数量（默认20）
    min_similarity: float = None      # 最小相似度阈值（0-1）
) -> List[Dict]
```

**返回格式：**
```python
[
    {
        'rank': 1,
        'file_path': 'C:/pictures/image1.jpg',
        'file_name': 'image1.jpg',
        'similarity': 0.85,  # 语义相似度（纯属性搜索为None）
        'width': 1920,
        'height': 1080,
        'file_size': 2048576  # 字节
    },
    ...
]
```

**使用示例：**

##### 示例1：纯语义搜索
```python
results = search_service.search_combined_optimized(
    query_text="红色的椅子",
    top_k=20
)
```

##### 示例2：语义 + 属性组合（推荐）
```python
results = search_service.search_combined_optimized(
    query_text="实验室设备",
    min_width=1920,
    min_height=1080,
    min_size=1024*1024,  # 1MB
    start_date="2024-01-01",
    top_k=20,
    min_similarity=0.3
)
```

##### 示例3：纯属性搜索（最快）
```python
results = search_service.search_combined_optimized(
    file_name="IMG_2024",
    min_width=1920,
    start_date="2024-01-01",
    top_k=50
)
```

##### 示例4：多条件精确搜索
```python
results = search_service.search_combined_optimized(
    query_text="办公室场景",
    file_name="office",
    min_size=500*1024,      # 500KB
    max_size=5*1024*1024,   # 5MB
    min_width=1280,
    max_width=3840,
    min_height=720,
    max_height=2160,
    start_date="2024-01-01",
    end_date="2024-12-31",
    top_k=30,
    min_similarity=0.25
)
```

---

#### 2. `search_similar_images_optimized()` - 优化的以图搜图

**功能：** 基于图片查找相似图片，支持属性过滤

```python
results = search_service.search_similar_images_optimized(
    image_path: str,                  # 查询图片路径
    file_name: str = None,            # 文件名过滤
    min_size: int = None,             # 最小文件大小
    max_size: int = None,             # 最大文件大小
    min_width: int = None,            # 最小宽度
    max_width: int = None,            # 最大宽度
    min_height: int = None,           # 最小高度
    max_height: int = None,           # 最大高度
    top_k: int = None                 # 返回结果数量
) -> List[Dict]
```

**使用示例：**

```python
# 基础以图搜图
results = search_service.search_similar_images_optimized(
    image_path="C:/example.jpg",
    top_k=20
)

# 以图搜图 + 属性过滤
results = search_service.search_similar_images_optimized(
    image_path="C:/example.jpg",
    min_width=1920,
    min_size=1024*1024,
    top_k=20
)
```

---

### 索引管理API

#### 3. `initialize_index()` - 构建索引

```python
from src.services.index_service import IndexService

index_service = IndexService()

success = index_service.initialize_index(
    directory: str,              # 图片目录路径
    force_rebuild: bool = False  # 是否强制重建
) -> bool
```

**示例：**
```python
# 首次构建
success = index_service.initialize_index(
    directory="C:/pictures",
    force_rebuild=True
)

# 加载已有索引
success = index_service.initialize_index(
    directory="C:/pictures",
    force_rebuild=False
)
```

---

#### 4. `sync_index()` - 增量同步

```python
stats = index_service.sync_index(
    directory: str  # 图片目录路径
) -> Dict[str, int]
```

**返回格式：**
```python
{
    'added': 10,    # 新增图片数
    'updated': 2,   # 更新图片数
    'deleted': 1    # 删除图片数
}
```

**示例：**
```python
stats = index_service.sync_index("C:/pictures")
print(f"新增: {stats['added']}, 更新: {stats['updated']}, 删除: {stats['deleted']}")
```

---

### 数据库查询API

#### 5. `search_by_attributes()` - 纯属性查询

```python
from src.database.db_manager import DatabaseManager

db_manager = DatabaseManager()

images = db_manager.search_by_attributes(
    file_name: str = None,
    min_size: int = None,
    max_size: int = None,
    start_date: str = None,
    end_date: str = None,
    min_width: int = None,
    max_width: int = None,
    min_height: int = None,
    max_height: int = None
) -> List[Dict]
```

**示例：**
```python
# 查找大尺寸图片
images = db_manager.search_by_attributes(
    min_width=1920,
    min_height=1080,
    min_size=1024*1024
)

# 查找特定日期范围的图片
images = db_manager.search_by_attributes(
    start_date="2024-01-01",
    end_date="2024-12-31"
)
```

---

## 🎯 性能优化建议

### 1. 查询策略选择

```python
# 场景1：只需要属性过滤（最快，<10ms）
results = search_service.search_combined_optimized(
    file_name="IMG",
    min_width=1920
)

# 场景2：属性 + 语义（快，20-50ms）
results = search_service.search_combined_optimized(
    query_text="椅子",
    min_width=1920
)

# 场景3：纯语义（正常，100-300ms）
results = search_service.search_combined_optimized(
    query_text="椅子"
)
```

### 2. 候选集大小控制

```python
# 推荐：先用属性缩小候选集
results = search_service.search_combined_optimized(
    query_text="实验室",
    min_width=1280,        # 缩小候选集
    start_date="2024-01-01"  # 进一步缩小
)

# 不推荐：纯语义搜索大量图片
results = search_service.search_combined_optimized(
    query_text="实验室"  # 需要搜索全部图片
)
```

### 3. 批量查询优化

```python
# 推荐：复用 SearchService 实例
search_service = SearchService()  # 只创建一次

for query in queries:
    results = search_service.search_combined_optimized(
        query_text=query
    )

# 不推荐：每次都创建新实例
for query in queries:
    search_service = SearchService()  # 重复加载模型
    results = search_service.search_combined_optimized(
        query_text=query
    )
```

---

## 📊 性能监控

### 查看日志

```python
from src.utils.logger import logger

# 日志会自动记录每次搜索的性能
# 查看日志文件: data/logs/app.log
```

**日志示例：**
```
INFO - 阶段1: 执行属性预过滤...
INFO - 属性过滤完成: 500 张候选图片, 耗时 8.5ms
INFO - 阶段2: 执行语义搜索...
INFO - 两阶段搜索完成: 候选集 500, 最终结果 20, 阶段2耗时 45.2ms, 总耗时 53.7ms
```

---

## 🔧 配置调优

### 修改配置文件 `config/config.yaml`

```yaml
# 搜索性能配置
search:
  top_k: 20                    # 默认返回结果数
  min_similarity: 0.2          # 默认最小相似度
  enable_cache: true           # 启用搜索缓存
  cache_size: 100              # 缓存大小

# FAISS配置
faiss:
  index_type: Flat             # 索引类型（Flat最精确）
  metric: IP                   # 相似度度量（IP=内积）
  normalize: true              # 向量归一化

# 模型配置
model:
  batch_size: 32               # 批处理大小
  device: auto                 # auto/cuda/cpu
```

---

## 🐛 错误处理

### 常见错误和解决方案

#### 错误1：索引未初始化
```python
# 错误信息
logger.warning("索引未初始化")

# 解决方案
index_service.initialize_index("C:/pictures", force_rebuild=True)
```

#### 错误2：查询向量生成失败
```python
# 错误信息
logger.error("查询向量生成失败")

# 解决方案
# 1. 检查查询文本是否为空
# 2. 检查图片路径是否存在
# 3. 检查CLIP模型是否正确加载
```

#### 错误3：候选集为空
```python
# 如果属性过滤后候选集为空
if not results:
    # 放宽属性条件或使用纯语义搜索
    results = search_service.search_combined_optimized(
        query_text="椅子"  # 不加属性过滤
    )
```

---

## 📝 完整示例代码

```python
from src.services.search_service import SearchService
from src.services.index_service import IndexService

# 1. 初始化服务
index_service = IndexService()
search_service = SearchService()

# 2. 构建索引（首次使用）
success = index_service.initialize_index(
    directory="C:/pictures",
    force_rebuild=True
)

if not success:
    print("索引构建失败")
    exit(1)

# 3. 执行搜索
results = search_service.search_combined_optimized(
    query_text="红色的椅子",
    min_width=1280,
    min_size=500*1024,
    start_date="2024-01-01",
    top_k=20,
    min_similarity=0.25
)

# 4. 处理结果
print(f"找到 {len(results)} 个结果")
for result in results:
    print(f"排名: {result['rank']}")
    print(f"文件: {result['file_name']}")
    print(f"相似度: {result['similarity']:.3f}")
    print(f"尺寸: {result['width']}x{result['height']}")
    print(f"大小: {result['file_size']/1024:.1f} KB")
    print("---")
```

---

## 🎓 进阶用法

### 自定义搜索策略

```python
# 根据候选集大小动态调整策略
def smart_search(query_text, **filters):
    # 先获取候选集大小
    candidates = db_manager.search_by_attributes(**filters)

    if len(candidates) < 50:
        # 小候选集：使用直接计算
        print("使用直接相似度计算")
    elif len(candidates) < 500:
        # 中等候选集：使用FAISS过滤
        print("使用FAISS过滤搜索")
    else:
        # 大候选集：建议增加属性过滤
        print("建议增加更多属性过滤条件")

    return search_service.search_combined_optimized(
        query_text=query_text,
        **filters
    )
```

---

**方案A API - 简单易用，性能卓越！** 🚀
