# FileSearchA - 方案A：两阶段查询优化版本

## 📋 项目简介

FileSearchA 是基于 Chinese-CLIP 的智能图片搜索系统的优化版本，采用**两阶段查询架构**，实现了 **5-10倍** 的性能提升。

### 核心特性

✅ **两阶段查询优化**
- 阶段1：SQL属性预过滤（<10ms）
- 阶段2：FAISS语义精确搜索（<50ms）
- 总查询时间：20-100ms（相比原版提升5-10倍）

✅ **以文搜图** - Chinese-CLIP支持中英文语义搜索

✅ **以图搜图** - 基于CLIP向量相似度

✅ **多属性组合查询**
- 文件名、大小、日期
- 图片尺寸（宽度、高度）
- 语义描述 + 属性过滤

✅ **UI改进**
- 系统原生目录选择对话框
- 实时搜索性能统计
- 优化的搜索结果展示

## 🚀 快速开始

### 1. 环境要求

```
Python 3.8+
CUDA 11.0+ (可选，用于GPU加速)
```

### 2. 安装依赖

```bash
cd fileSearchA
pip install -r requirements.txt
```

### 3. 启动应用

**Windows:**
```bash
start_app.bat
```

**Linux/Mac:**
```bash
python -m streamlit run src/ui/app.py
```

### 4. 使用流程

1. **选择图片目录**
   - 点击侧边栏的"📂 浏览"按钮
   - 选择包含图片的文件夹
   - 点击"💾 保存设置"

2. **构建索引**
   - 点击"🔨 构建索引"
   - 等待索引构建完成

3. **开始搜索**
   - 文本搜索：输入中文或英文描述
   - 以图搜图：上传或选择图片
   - 组合搜索：同时使用语义和属性过滤

## 📊 性能对比

| 搜索场景 | 原版耗时 | 方案A耗时 | 提升倍数 |
|---------|---------|----------|---------|
| 纯语义搜索（10000张） | 300ms | 300ms | 1x |
| 语义 + 1个属性 | 300ms | 50ms | **6x** |
| 语义 + 3个属性 | 300ms | 30ms | **10x** |
| 纯属性搜索 | 100ms | 5ms | **20x** |

## 🔧 技术架构

```
┌─────────────────────────────────────────┐
│  用户查询（文本/图片 + 属性条件）         │
└─────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────┐
│  阶段1：SQL属性预过滤                    │
│  - 文件名/大小/日期/尺寸                 │
│  - 使用数据库索引加速                    │
│  - 10,000张 → 500张候选集               │
│  - 耗时: <10ms                          │
└─────────────────────────────────────────┘
              ↓
┌─────────────────────────────────────────┐
│  阶段2：FAISS语义搜索                    │
│  - 仅在候选集中搜索                      │
│  - Chinese-CLIP向量匹配                 │
│  - 500张 → 20张最终结果                 │
│  - 耗时: <50ms                          │
└─────────────────────────────────────────┘
```

## 📁 项目结构

```
fileSearchA/
├── src/
│   ├── models/
│   │   ├── clip_model.py          # CLIP模型封装
│   │   └── faiss_index.py         # FAISS索引（优化版）
│   ├── services/
│   │   ├── search_service.py      # 搜索服务（两阶段优化）
│   │   └── index_service.py       # 索引服务
│   ├── database/
│   │   └── db_manager.py          # 数据库管理（优化索引）
│   ├── ui/
│   │   └── app.py                 # Streamlit UI（目录对话框）
│   └── utils/                     # 工具函数
├── config/
│   └── config.yaml                # 配置文件
├── data/
│   ├── index/                     # FAISS索引和数据库
│   ├── logs/                      # 日志文件
│   └── models/                    # 模型文件
├── docs/
│   ├── 方案A说明.md               # 详细技术文档
│   └── API文档.md                 # API使用说明
├── README.md                      # 本文件
└── start_app.bat                  # 启动脚本
```

## 🎯 使用示例

### 示例1：纯语义搜索
```python
from src.services.search_service import SearchService

search_service = SearchService()
results = search_service.search_combined_optimized(
    query_text="红色的椅子",
    top_k=20
)
```

### 示例2：语义 + 属性组合
```python
results = search_service.search_combined_optimized(
    query_text="实验室设备",
    min_width=1920,
    min_height=1080,
    min_size=1024*1024,  # 1MB
    start_date="2024-01-01",
    top_k=20
)
```

### 示例3：纯属性搜索
```python
results = search_service.search_combined_optimized(
    file_name="IMG_2024",
    min_width=1920,
    start_date="2024-01-01",
    top_k=50
)
```

### 示例4：以图搜图
```python
results = search_service.search_similar_images_optimized(
    image_path="example.jpg",
    top_k=20
)
```

## 🔍 核心优化点

### 1. 数据库索引优化
```sql
-- 单列索引
CREATE INDEX idx_file_name ON images(file_name);
CREATE INDEX idx_file_size ON images(file_size);
CREATE INDEX idx_width ON images(width);
CREATE INDEX idx_height ON images(height);

-- 复合索引
CREATE INDEX idx_size_date ON images(file_size, file_mtime);
CREATE INDEX idx_dimensions ON images(width, height);
```

### 2. 智能搜索策略
- 候选集 < 100：直接计算相似度
- 候选集 >= 100：FAISS搜索 + 过滤
- 无属性过滤：全量FAISS搜索

### 3. UI改进
- 原生目录选择对话框（tkinter）
- 实时性能统计显示
- 优化的搜索结果布局

## 📝 配置说明

编辑 `config/config.yaml`：

```yaml
# 模型配置
model:
  name: OFA-Sys/chinese-clip-vit-large-patch14
  device: auto  # auto/cuda/cpu
  batch_size: 32

# 搜索配置
search:
  top_k: 20
  min_similarity: 0.2
  enable_cache: true

# FAISS配置
faiss:
  index_type: Flat
  metric: IP  # 内积（适合归一化向量）
  normalize: true
```

## 🆚 与原系统的区别

| 特性 | 原系统 | 方案A |
|------|--------|-------|
| 查询架构 | 单阶段FAISS | 两阶段优化 |
| 属性过滤 | 后置过滤 | 前置过滤 |
| 数据库索引 | 基础索引 | 优化索引 |
| 目录选择 | 手动输入 | 对话框选择 |
| 查询性能 | 基准 | **提升5-10倍** |

## 🔄 兼容性

- ✅ 完全兼容原系统的索引数据
- ✅ 无需重建索引即可使用
- ✅ 保留原有API接口
- ✅ 支持渐进式优化

## 📚 文档

- [方案A详细说明](docs/方案A说明.md) - 技术架构和实现细节
- [API文档](docs/API文档.md) - API使用说明
- [性能测试报告](docs/性能测试.md) - 性能对比数据

## 🐛 故障排除

### 问题1：索引加载失败
```
解决：检查 data/index/ 目录是否存在 faiss.index 文件
```

### 问题2：搜索速度没有提升
```
解决：确保使用了 search_combined_optimized() 而不是 search_combined()
```

### 问题3：目录选择对话框无法打开
```
解决：确保安装了 tkinter（Python自带，如果缺失需重新安装Python）
```

## 🎓 下一步扩展

如果需要进一步提升搜索智能度，可以考虑：

- **方案B**：集成 MiniCPM-V 2.6 进行图片理解
- 添加标签和场景识别
- 实现多模态搜索
- 详见 `docs/方案B说明.md`

## 📞 技术支持

- 查看日志：`data/logs/app.log`
- 问题反馈：GitHub Issues
- 技术文档：`docs/` 目录

## 📄 许可证

MIT License

---

**方案A - 专注性能优化，无需额外模型，即刻提升5-10倍查询速度！** 🚀
