"""
Streamlit用户界面
"""
import os
import sys
import streamlit as st
from pathlib import Path
from datetime import datetime
from typing import Optional

# 添加项目根目录到Python路径
root_dir = Path(__file__).parent.parent.parent
sys.path.insert(0, str(root_dir))

from src.config import config
from src.services.index_service import IndexService
from src.services.search_service import SearchService
from src.services.monitor_service import MonitorService
from src.utils.logger import logger


# 页面配置
st.set_page_config(
    page_title=config.get('ui.page_title', 'ImageSearchAI'),
    page_icon=config.get('ui.page_icon', '🔍'),
    layout=config.get('ui.layout', 'wide'),
    initial_sidebar_state='expanded'
)


class ImageSearchApp:
    """图片搜索应用主类"""

    def __init__(self):
        self.index_service = IndexService()
        self.search_service = SearchService()
        self.monitor_service = MonitorService()

        # 初始化session state
        if 'initialized' not in st.session_state:
            st.session_state.initialized = False
            st.session_state.watch_directory = config.get('image.watch_directory', '')
            st.session_state.monitoring = False

    def run(self):
        """运行应用"""
        # 侧边栏
        self.render_sidebar()

        # 主内容区
        self.render_main_content()

    def render_sidebar(self):
        """渲染侧边栏"""
        with st.sidebar:
            st.title("⚙️ 系统设置")

            # 图片目录设置
            st.subheader("📁 图片目录")

            # 方案A优化：添加目录选择对话框
            col_dir1, col_dir2 = st.columns([3, 1])
            with col_dir1:
                directory = st.text_input(
                    "监控目录",
                    value=st.session_state.watch_directory,
                    placeholder="请选择或输入图片目录路径",
                    key="dir_input"
                )

            with col_dir2:
                if st.button("📂 浏览", use_container_width=True, key="browse_btn"):
                    selected_dir = self._select_directory()
                    if selected_dir:
                        st.session_state.watch_directory = selected_dir
                        st.rerun()

            # 保存按钮
            if st.button("💾 保存设置", use_container_width=True):
                if directory and os.path.exists(directory):
                    st.session_state.watch_directory = directory
                    config.set('image.watch_directory', directory)
                    config.save()
                    st.success("✅ 设置已保存")
                else:
                    st.error("❌ 目录不存在")

            st.divider()

            # 索引管理
            st.subheader("🗂️ 索引管理")

            if st.button("🔨 构建索引", use_container_width=True):
                if st.session_state.watch_directory:
                    with st.spinner("正在构建索引，请稍候..."):
                        success = self.index_service.initialize_index(
                            st.session_state.watch_directory,
                            force_rebuild=True
                        )
                        if success:
                            st.success("索引构建成功！")
                            st.session_state.initialized = True
                        else:
                            st.error("索引构建失败")
                else:
                    st.warning("请先设置图片目录")

            if st.button("🔄 同步索引", use_container_width=True):
                if st.session_state.watch_directory:
                    with st.spinner("正在同步索引..."):
                        stats = self.index_service.sync_index(st.session_state.watch_directory)
                        st.success(f"同步完成！新增: {stats['added']}, 更新: {stats['updated']}, 删除: {stats['deleted']}")
                else:
                    st.warning("请先设置图片目录")

            st.divider()

            # 文件监控
            st.subheader("👁️ 文件监控")

            monitor_enabled = st.checkbox(
                "启用自动监控",
                value=st.session_state.monitoring
            )

            if monitor_enabled and not st.session_state.monitoring:
                if st.session_state.watch_directory:
                    if self.monitor_service.start(st.session_state.watch_directory):
                        st.session_state.monitoring = True
                        st.success("监控已启动")
                else:
                    st.warning("请先设置图片目录")
            elif not monitor_enabled and st.session_state.monitoring:
                self.monitor_service.stop()
                st.session_state.monitoring = False
                st.info("监控已停止")

            # 显示监控状态
            if st.session_state.monitoring:
                st.success("● 监控运行中")
            else:
                st.info("○ 监控未启动")

            st.divider()

            # 索引统计
            st.subheader("📊 索引统计")
            stats = self.index_service.get_index_stats()

            st.metric("图片总数", stats['total_images'])
            st.metric("向量维度", stats['dimension'] if stats['dimension'] else 'N/A')

            if stats['last_sync_time'] != '未同步':
                try:
                    sync_time = datetime.fromtimestamp(float(stats['last_sync_time']))
                    st.text(f"最后同步: {sync_time.strftime('%Y-%m-%d %H:%M:%S')}")
                except:
                    st.text(f"最后同步: {stats['last_sync_time']}")
            else:
                st.text("最后同步: 未同步")

            st.divider()

            # 关于
            st.subheader("ℹ️ 关于")
            st.text(f"版本: {config.get('system.version', '1.0.0')}")
            st.text("基于 CLIP + FAISS")
            st.text("© 2024 ImageSearchAI")

    def render_main_content(self):
        """渲染主内容区"""
        st.title("🔍 ImageSearchAI - 智能图片搜索")

        # 检查是否已初始化
        if not st.session_state.watch_directory:
            st.warning("⚠️ 请先在侧边栏设置图片目录并构建索引")
            return

        # 搜索标签页
        tab1, tab2, tab3, tab4 = st.tabs(["🔎 文本搜索", "🖼️ 以图搜图", "📜 搜索历史", "📈 系统日志"])

        with tab1:
            self.render_search_tab()

        with tab2:
            self.render_image_search_tab()

        with tab3:
            self.render_history_tab()

        with tab4:
            self.render_logs_tab()

    def render_search_tab(self):
        """渲染搜索标签页"""
        st.subheader("通过文本描述搜索图片")

        # 添加搜索提示
        with st.expander("💡 搜索技巧（点击展开）", expanded=False):
            st.markdown("""
            **为了获得更准确的搜索结果，建议：**

            1. **支持中英文查询**（Chinese-CLIP 模型）
               - ✓ 中文：`椅子`, `实验室`, `教堂`, `卡通人物`, `垃圾桶`
               - ✓ 英文：`chair`, `laboratory`, `church`, `cartoon character`

            2. **使用具体的描述**
               - ✓ 推荐：`房间里的椅子`, `穿红色衣服的人`, `蓝天白云`
               - ✗ 不推荐：`图片`, `照片`, `东西`

            3. **常用查询示例**
               - 物体：`椅子`, `桌子`, `汽车`, `树`, `花`
               - 场景：`室内`, `室外`, `实验室`, `办公室`, `厨房`
               - 人物：`人`, `小孩`, `女人`, `男人`, `卡通人物`
               - 动物：`猫`, `狗`, `鸟`, `昆虫`, `鱼`
               - 自然：`山`, `海洋`, `森林`, `日落`, `天空`
            """)

        # 基本搜索
        st.markdown("### 基本搜索")
        col1, col2, col3 = st.columns([5, 2, 2])
        with col1:
            query = st.text_input(
                "语义描述",
                placeholder="支持中英文，如：椅子、实验室、教堂、chair、laboratory...",
                label_visibility="collapsed",
                key="semantic_query"
            )

        with col2:
            top_k = st.number_input(
                "结果数量",
                min_value=1,
                max_value=100,
                value=config.get('search.top_k', 20),
                label_visibility="collapsed"
            )

        with col3:
            min_similarity = st.number_input(
                "最小相似度",
                min_value=0.0,
                max_value=1.0,
                value=config.get('search.min_similarity', 0.2),
                step=0.05,
                format="%.2f",
                help="过滤低于此相似度的结果"
            )

        # 高级搜索选项
        with st.expander("🔧 高级搜索选项（可选）", expanded=False):
            st.markdown("**日期过滤**")
            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.caption("创建日期区间")
                create_start = st.date_input("开始日期", value=None, key="create_start", label_visibility="collapsed")
                create_end = st.date_input("结束日期", value=None, key="create_end", label_visibility="collapsed")

            with col_d2:
                st.caption("最近访问日期区间")
                access_start = st.date_input("开始日期", value=None, key="access_start", label_visibility="collapsed")
                access_end = st.date_input("结束日期", value=None, key="access_end", label_visibility="collapsed")

            st.markdown("**文件属性过滤**")
            col_a1, col_a2 = st.columns(2)
            with col_a1:
                file_name = st.text_input(
                    "文件名包含",
                    placeholder="例如：photo, IMG, 2024...",
                    help="模糊匹配文件名"
                )

                min_size = st.number_input(
                    "最小文件大小 (KB)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

                min_width = st.number_input(
                    "最小宽度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

            with col_a2:
                max_size = st.number_input(
                    "最大文件大小 (KB)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

                max_width = st.number_input(
                    "最大宽度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

            col_a3, col_a4 = st.columns(2)
            with col_a3:
                min_height = st.number_input(
                    "最小高度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

            with col_a4:
                max_height = st.number_input(
                    "最大高度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制"
                )

        # 搜索按钮
        if st.button("🔍 搜索", type="primary", use_container_width=True):
            # 检查是否有任何搜索条件
            has_semantic = bool(query and query.strip())
            has_attributes = any([
                file_name,
                min_size > 0,
                max_size > 0,
                create_start, create_end,
                access_start, access_end,
                min_width > 0,
                max_width > 0,
                min_height > 0,
                max_height > 0
            ])

            if not has_semantic and not has_attributes:
                st.warning("请输入语义描述或设置属性过滤条件")
                return

            with st.spinner("正在搜索..."):
                # 方案A优化：使用两阶段优化搜索
                results = self.search_service.search_combined_optimized(
                    query_text=query if has_semantic else None,
                    file_name=file_name if file_name else None,
                    min_size=min_size * 1024 if min_size > 0 else None,
                    max_size=max_size * 1024 if max_size > 0 else None,
                    start_date=create_start.strftime('%Y-%m-%d') if create_start else None,
                    end_date=create_end.strftime('%Y-%m-%d') if create_end else None,
                    min_width=min_width if min_width > 0 else None,
                    max_width=max_width if max_width > 0 else None,
                    min_height=min_height if min_height > 0 else None,
                    max_height=max_height if max_height > 0 else None,
                    top_k=top_k,
                    min_similarity=min_similarity
                )

                if results:
                    # 显示搜索统计
                    if has_semantic and has_attributes:
                        st.success(f"找到 {len(results)} 个同时满足语义和属性条件的图片")
                    elif has_semantic:
                        st.success(f"找到 {len(results)} 个语义相关的图片")
                    else:
                        st.success(f"找到 {len(results)} 个符合属性条件的图片")

                    self.display_results(results)
                else:
                    st.warning("未找到符合条件的图片")


    def render_image_search_tab(self):
        """渲染以图搜图标签页"""
        st.subheader("通过图片查找相似图片")

        # 选择搜索方式
        search_method = st.radio(
            "选择图片来源",
            ["从索引中选择", "上传图片文件", "输入图片路径"],
            horizontal=True
        )

        query_image_path = None

        if search_method == "从索引中选择":
            # 从已索引的图片中选择
            all_images = self.index_service.db_manager.get_all_images()
            if all_images:
                # 显示图片选择器
                image_options = {img['file_name']: img['file_path'] for img in all_images[:100]}  # 限制显示数量
                selected_name = st.selectbox("选择图片", list(image_options.keys()))
                query_image_path = image_options[selected_name]

                # 预览选中的图片
                st.image(query_image_path, caption="查询图片", width=300)
            else:
                st.warning("索引中没有图片，请先构建索引")

        elif search_method == "上传图片文件":
            # 上传图片
            uploaded_file = st.file_uploader(
                "选择图片文件",
                type=['jpg', 'jpeg', 'png', 'bmp', 'gif', 'webp']
            )
            if uploaded_file:
                # 保存临时文件
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix=Path(uploaded_file.name).suffix) as tmp_file:
                    tmp_file.write(uploaded_file.getvalue())
                    query_image_path = tmp_file.name

                # 预览上传的图片
                st.image(uploaded_file, caption="查询图片", width=300)

        else:  # 输入图片路径
            query_image_path = st.text_input(
                "输入图片完整路径",
                placeholder="例如: D:/Pictures/photo.jpg"
            )
            if query_image_path and os.path.exists(query_image_path):
                try:
                    st.image(query_image_path, caption="查询图片", width=300)
                except:
                    st.error("无法加载图片")

        # 基本搜索参数
        st.markdown("### 基本搜索")
        col1, col2, col3 = st.columns([5, 2, 2])
        with col2:
            top_k = st.number_input(
                "结果数量",
                min_value=1,
                max_value=100,
                value=config.get('search.top_k', 20),
                label_visibility="collapsed",
                key="image_search_top_k"
            )

        with col3:
            min_similarity = st.number_input(
                "最小相似度",
                min_value=0.0,
                max_value=1.0,
                value=config.get('search.min_similarity', 0.2),
                step=0.05,
                format="%.2f",
                help="过滤低于此相似度的结果",
                key="image_search_min_similarity"
            )

        # 高级搜索选项
        with st.expander("🔧 高级搜索选项（可选）", expanded=False):
            st.markdown("**日期过滤**")
            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.caption("创建日期区间")
                create_start_img = st.date_input("开始日期", value=None, key="img_create_start", label_visibility="collapsed")
                create_end_img = st.date_input("结束日期", value=None, key="img_create_end", label_visibility="collapsed")

            with col_d2:
                st.caption("最近访问日期区间")
                access_start_img = st.date_input("开始日期", value=None, key="img_access_start", label_visibility="collapsed")
                access_end_img = st.date_input("结束日期", value=None, key="img_access_end", label_visibility="collapsed")

            st.markdown("**文件属性过滤**")

            col_a1, col_a2 = st.columns(2)
            with col_a1:
                file_name_img = st.text_input(
                    "文件名包含",
                    placeholder="例如：photo, IMG, 2024...",
                    help="模糊匹配文件名",
                    key="image_search_file_name"
                )

                min_size_img = st.number_input(
                    "最小文件大小 (KB)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_min_size"
                )

                min_width_img = st.number_input(
                    "最小宽度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_min_width"
                )

            with col_a2:
                max_size_img = st.number_input(
                    "最大文件大小 (KB)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_max_size"
                )

                max_width_img = st.number_input(
                    "最大宽度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_max_width"
                )

            col_a3, col_a4 = st.columns(2)
            with col_a3:
                min_height_img = st.number_input(
                    "最小高度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_min_height"
                )

            with col_a4:
                max_height_img = st.number_input(
                    "最大高度 (像素)",
                    min_value=0,
                    value=0,
                    step=100,
                    help="0 表示不限制",
                    key="image_search_max_height"
                )

        # 搜索按钮
        if st.button("🔍 搜索相似图片", type="primary", use_container_width=True):
            if query_image_path and os.path.exists(query_image_path):
                with st.spinner("正在搜索相似图片..."):
                    # 方案A优化：使用两阶段优化搜索（支持属性过滤）
                    results = self.search_service.search_combined_optimized(
                        query_text=None,
                        query_image=query_image_path,
                        file_name=file_name_img if file_name_img else None,
                        min_size=min_size_img * 1024 if min_size_img > 0 else None,
                        max_size=max_size_img * 1024 if max_size_img > 0 else None,
                        start_date=create_start_img.strftime('%Y-%m-%d') if create_start_img else None,
                        end_date=create_end_img.strftime('%Y-%m-%d') if create_end_img else None,
                        min_width=min_width_img if min_width_img > 0 else None,
                        max_width=max_width_img if max_width_img > 0 else None,
                        min_height=min_height_img if min_height_img > 0 else None,
                        max_height=max_height_img if max_height_img > 0 else None,
                        top_k=top_k,
                        min_similarity=min_similarity
                    )

                    if results:
                        st.success(f"找到 {len(results)} 个相似图片")
                        self.display_results(results)
                    else:
                        st.warning("未找到相似图片")
            else:
                st.warning("请选择或上传有效的图片")

    def display_results(self, results):
        """显示搜索结果"""
        results_per_row = config.get('ui.results_per_row', 4)

        for i in range(0, len(results), results_per_row):
            cols = st.columns(results_per_row)

            for j, col in enumerate(cols):
                if i + j < len(results):
                    result = results[i + j]

                    with col:
                        try:
                            # 显示图片
                            st.image(
                                result['file_path'],
                                use_container_width=True
                            )

                            # 显示信息
                            st.caption(f"**{result['file_name']}**")
                            st.caption(f"相似度: {result['similarity']:.3f}")
                            st.caption(f"尺寸: {result['width']}x{result['height']}")

                            # 文件大小
                            size_mb = result['file_size'] / (1024 * 1024)
                            st.caption(f"大小: {size_mb:.2f} MB")

                        except Exception as e:
                            st.error(f"加载图片失败: {e}")

    def render_history_tab(self):
        """渲染搜索历史标签页"""
        st.subheader("搜索历史")

        history = self.search_service.get_search_history(20)

        if history:
            for item in history:
                with st.expander(
                    f"🔍 {item['query_text']} - {item['result_count']} 个结果",
                    expanded=False
                ):
                    st.text(f"搜索时间: {item['created_at']}")
                    st.text(f"耗时: {item['search_time']:.3f} 秒")
                    st.text(f"结果数量: {item['result_count']}")
        else:
            st.info("暂无搜索历史")

    def render_logs_tab(self):
        """渲染日志标签页"""
        st.subheader("系统日志")

        # 获取索引日志
        logs = self.index_service.db_manager.get_index_logs(50)

        if logs:
            # 统计
            success_count = sum(1 for log in logs if log['status'] == 'success')
            failed_count = sum(1 for log in logs if log['status'] == 'failed')

            col1, col2, col3 = st.columns(3)
            col1.metric("总操作", len(logs))
            col2.metric("成功", success_count)
            col3.metric("失败", failed_count)

            st.divider()

            # 显示日志
            for log in logs:
                status_icon = "✅" if log['status'] == 'success' else "❌"
                operation_map = {
                    'add': '新增',
                    'update': '更新',
                    'delete': '删除'
                }
                operation = operation_map.get(log['operation'], log['operation'])

                with st.expander(
                    f"{status_icon} {operation} - {Path(log['file_path']).name}",
                    expanded=False
                ):
                    st.text(f"操作: {operation}")
                    st.text(f"文件: {log['file_path']}")
                    st.text(f"状态: {log['status']}")
                    st.text(f"时间: {log['created_at']}")
                    if log['error_message']:
                        st.error(f"错误: {log['error_message']}")
        else:
            st.info("暂无日志记录")

    def _select_directory(self) -> Optional[str]:
        """
        方案A优化：打开系统原生目录选择对话框

        Returns:
            选择的目录路径，如果取消则返回None
        """
        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()  # 隐藏主窗口
            root.wm_attributes('-topmost', 1)  # 置顶显示

            directory = filedialog.askdirectory(
                title="选择图片目录",
                initialdir=st.session_state.watch_directory or os.path.expanduser("~")
            )

            root.destroy()
            return directory if directory else None

        except Exception as e:
            logger.error(f"目录选择失败: {e}", exc_info=True)
            st.error(f"目录选择失败: {e}")
            return None


def main():
    """主函数"""
    try:
        app = ImageSearchApp()
        app.run()
    except Exception as e:
        st.error(f"应用运行错误: {e}")
        logger.error(f"应用运行错误: {e}", exc_info=True)


if __name__ == "__main__":
    main()
