"""
Gradio web application for local image file search.

Run with:
    python app.py

Then open the URL printed in the terminal (default: http://127.0.0.1:7860).
"""

import os

import gradio as gr

from searcher import ImageSearcher

# ---------------------------------------------------------------------------
# Global searcher instance (shared across all UI interactions)
# ---------------------------------------------------------------------------
searcher = ImageSearcher()


# ---------------------------------------------------------------------------
# Handler functions called by Gradio event listeners
# ---------------------------------------------------------------------------

def load_and_index(directory: str, progress=gr.Progress(track_tqdm=True)):
    """Load the CLIP model (first call only) and index all images in *directory*."""
    if not directory or not directory.strip():
        return "⚠️ 请输入图片目录路径"
    try:
        if searcher.model is None:
            progress(0, desc="正在加载 CLIP 模型（首次运行需要下载，请耐心等待）…")
            searcher.load_model()

        def prog_cb(fraction: float, desc: str) -> None:
            progress(fraction, desc=desc)

        count = searcher.index_directory(directory.strip(), progress_callback=prog_cb)
        if count == 0:
            return f"⚠️ 目录中未找到图片文件：{directory}"
        return f"✅ 已成功索引 {count} 张图片（目录：{directory}）"
    except Exception as exc:
        return f"❌ 错误：{exc}"


def reindex(directory: str, progress=gr.Progress(track_tqdm=True)):
    """Clear the on-disk cache then re-index the directory."""
    if not directory or not directory.strip():
        return "⚠️ 请输入图片目录路径"
    try:
        searcher.clear_cache(directory.strip())
        return load_and_index(directory, progress)
    except Exception as exc:
        return f"❌ 错误：{exc}"


def search_by_text(query: str, top_k: int):
    if not query or not query.strip():
        return [], "⚠️ 请输入搜索描述"
    if not searcher.is_indexed:
        return [], "⚠️ 请先索引目录"
    try:
        results = searcher.search_by_text(query.strip(), int(top_k))
        gallery = [(path, f"相似度 {score:.1%}") for path, score in results]
        return gallery, f"找到 {len(gallery)} 张匹配图片"
    except Exception as exc:
        return [], f"❌ 搜索出错：{exc}"


def search_by_image(ref_image, top_k: int):
    if ref_image is None:
        return [], "⚠️ 请上传参考图片"
    if not searcher.is_indexed:
        return [], "⚠️ 请先索引目录"
    try:
        results = searcher.search_by_image(ref_image, int(top_k))
        gallery = [(path, f"相似度 {score:.1%}") for path, score in results]
        return gallery, f"找到 {len(gallery)} 张相似图片"
    except Exception as exc:
        return [], f"❌ 搜索出错：{exc}"


def search_by_filename(keyword: str):
    if not searcher.is_indexed:
        return [], "⚠️ 请先索引目录"
    try:
        results = searcher.search_by_filename(keyword)
        # Limit gallery display to 100 items to keep the UI responsive
        gallery = [(path, os.path.basename(path)) for path, _ in results[:100]]
        total = len(results)
        note = f"（仅显示前 100 张）" if total > 100 else ""
        return gallery, f"找到 {total} 张匹配图片{note}"
    except Exception as exc:
        return [], f"❌ 搜索出错：{exc}"


# ---------------------------------------------------------------------------
# Gradio UI
# ---------------------------------------------------------------------------

with gr.Blocks(title="本地图像文件搜索") as demo:
    gr.Markdown(
        """
        # 🔍 本地图像文件搜索
        支持**文本描述搜索**、**以图搜图**和**文件名搜索**三种方式，
        利用 [CLIP](https://openai.com/blog/clip/) 模型理解图片内容。
        """
    )

    # ---- Directory indexing ----
    with gr.Group():
        gr.Markdown("### 📁 第一步：选择并索引图片目录")
        with gr.Row():
            dir_input = gr.Textbox(
                label="图片目录路径",
                placeholder="例如：/home/user/Pictures  或  C:\\Users\\user\\Pictures",
                scale=4,
            )
            index_btn = gr.Button("🔄 索引目录", variant="primary", scale=1)
            reindex_btn = gr.Button("🔃 重新索引", scale=1)
        index_status = gr.Textbox(label="索引状态", interactive=False)

    index_btn.click(load_and_index, inputs=[dir_input], outputs=[index_status])
    reindex_btn.click(reindex, inputs=[dir_input], outputs=[index_status])

    gr.Markdown("### 🔎 第二步：选择搜索方式")

    with gr.Tabs():
        # ----------------------------------------------------------------
        # Tab 1 – Text search
        # ----------------------------------------------------------------
        with gr.Tab("📝 文本搜索"):
            gr.Markdown(
                "用自然语言描述想找的图片，例如：`椅子`、`猫`、`蓝色的天空`、`a cat sitting on a chair`"
            )
            with gr.Row():
                text_query = gr.Textbox(
                    label="搜索描述（支持中英文）",
                    placeholder="例如：椅子、猫、蓝色汽车…",
                    scale=4,
                )
                text_top_k = gr.Slider(1, 50, value=12, step=1, label="最多返回张数", scale=1)
            text_btn = gr.Button("🔍 搜索", variant="primary")
            text_status = gr.Textbox(label="结果", interactive=False)
            text_gallery = gr.Gallery(label="搜索结果", columns=4, height="auto", object_fit="contain")

            text_btn.click(
                search_by_text,
                inputs=[text_query, text_top_k],
                outputs=[text_gallery, text_status],
            )
            text_query.submit(
                search_by_text,
                inputs=[text_query, text_top_k],
                outputs=[text_gallery, text_status],
            )

        # ----------------------------------------------------------------
        # Tab 2 – Image similarity search
        # ----------------------------------------------------------------
        with gr.Tab("🖼️ 以图搜图"):
            gr.Markdown("上传一张参考图片，找出与其视觉内容相似的图片")
            with gr.Row():
                img_query = gr.Image(label="参考图片", type="pil", scale=1)
                with gr.Column(scale=2):
                    img_top_k = gr.Slider(1, 50, value=12, step=1, label="最多返回张数")
                    img_btn = gr.Button("🔍 搜索相似图片", variant="primary")
                    img_status = gr.Textbox(label="结果", interactive=False)
            img_gallery = gr.Gallery(label="相似图片", columns=4, height="auto", object_fit="contain")

            img_btn.click(
                search_by_image,
                inputs=[img_query, img_top_k],
                outputs=[img_gallery, img_status],
            )

        # ----------------------------------------------------------------
        # Tab 3 – Filename search
        # ----------------------------------------------------------------
        with gr.Tab("📂 文件名搜索"):
            gr.Markdown("按文件名中的关键词搜索（不区分大小写，支持部分匹配）")
            with gr.Row():
                fname_query = gr.Textbox(
                    label="文件名关键词",
                    placeholder="输入文件名的一部分，留空显示全部…",
                    scale=4,
                )
                fname_btn = gr.Button("🔍 搜索", variant="primary", scale=1)
            fname_status = gr.Textbox(label="结果", interactive=False)
            fname_gallery = gr.Gallery(label="搜索结果", columns=4, height="auto", object_fit="contain")

            fname_btn.click(
                search_by_filename,
                inputs=[fname_query],
                outputs=[fname_gallery, fname_status],
            )
            fname_query.submit(
                search_by_filename,
                inputs=[fname_query],
                outputs=[fname_gallery, fname_status],
            )

    gr.Markdown(
        """
        ---
        💡 **提示**
        - 索引结果会缓存在图片目录下（`.image_search_cache.npz`），下次启动可快速加载。
        - 如需重新索引（例如目录有新增图片），点击「重新索引」按钮。
        - 文本搜索以英文描述效果最佳，中文也可正常使用。
        """
    )

if __name__ == "__main__":
    demo.launch(theme=gr.themes.Soft())
