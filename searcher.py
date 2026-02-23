"""
Core image search engine using CLIP for text-to-image and image-to-image search.
"""

import logging
import os
from pathlib import Path

import numpy as np
from PIL import Image, UnidentifiedImageError
import torch
from transformers import CLIPModel, CLIPProcessor

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff"}
_CACHE_FILENAME = ".image_search_cache.npz"


class ImageSearcher:
    """Local image search engine backed by CLIP embeddings.

    Supports three search modes:
    * Text search  – find images matching a natural-language description.
    * Image search – find images visually similar to a reference image.
    * Filename search – find images whose filename contains a keyword.
    """

    def __init__(self):
        self.model: CLIPModel | None = None
        self.processor: CLIPProcessor | None = None
        self.image_paths: list[str] = []
        self._embeddings: np.ndarray | None = None  # shape (N, D)

    # ------------------------------------------------------------------
    # Model loading
    # ------------------------------------------------------------------

    def load_model(self, model_name: str = "openai/clip-vit-base-patch32") -> None:
        """Download and cache the CLIP model weights."""
        self.model = CLIPModel.from_pretrained(model_name)
        self.processor = CLIPProcessor.from_pretrained(model_name)
        self.model.eval()

    # ------------------------------------------------------------------
    # Indexing
    # ------------------------------------------------------------------

    def index_directory(
        self,
        directory: str,
        progress_callback=None,
    ) -> int:
        """Scan *directory* recursively and build CLIP embeddings for every image.

        Parameters
        ----------
        directory:
            Root path to scan.
        progress_callback:
            Optional callable ``(fraction: float, description: str) -> None``
            that is called after each image is processed.

        Returns
        -------
        int
            Number of images successfully indexed.
        """
        directory = os.path.expanduser(directory.strip())
        if not os.path.isdir(directory):
            raise ValueError(f"目录不存在: {directory}")

        # ---- try loading a previously-saved cache ----
        cache_path = os.path.join(directory, _CACHE_FILENAME)
        if os.path.exists(cache_path):
            try:
                data = np.load(cache_path, allow_pickle=False)
                self.image_paths = list(data["paths"].astype(str))
                self._embeddings = data["embeddings"]
                return len(self.image_paths)
            except (OSError, KeyError, ValueError) as exc:
                logger.warning("Cache load failed (%s), re-indexing: %s", cache_path, exc)

        # ---- collect image paths ----
        paths: list[str] = []
        for root, _, files in os.walk(directory):
            for fname in sorted(files):
                if Path(fname).suffix.lower() in IMAGE_EXTENSIONS:
                    paths.append(os.path.join(root, fname))

        if not paths:
            self.image_paths = []
            self._embeddings = np.empty((0, 512), dtype=np.float32)
            return 0

        # ---- compute embeddings ----
        valid_paths: list[str] = []
        embeddings: list[np.ndarray] = []
        total = len(paths)

        for i, path in enumerate(paths):
            if progress_callback:
                progress_callback(
                    i / total,
                    f"处理中 {i + 1}/{total}: {os.path.basename(path)}",
                )
            try:
                emb = self._encode_image_file(path)
                valid_paths.append(path)
                embeddings.append(emb)
            except (OSError, UnidentifiedImageError) as exc:
                logger.warning("Skipping %s: %s", path, exc)

        self.image_paths = valid_paths
        self._embeddings = (
            np.stack(embeddings).astype(np.float32) if embeddings else np.empty((0, 512), dtype=np.float32)
        )

        # ---- persist cache ----
        try:
            np.savez(
                cache_path,
                paths=np.array(self.image_paths, dtype=str),
                embeddings=self._embeddings,
            )
        except (OSError, PermissionError) as exc:
            logger.warning("Could not save cache to %s: %s", cache_path, exc)

        return len(self.image_paths)

    def clear_cache(self, directory: str) -> None:
        """Delete the on-disk embedding cache for *directory*."""
        cache_path = os.path.join(os.path.expanduser(directory), _CACHE_FILENAME)
        if os.path.exists(cache_path):
            os.remove(cache_path)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------

    def search_by_text(self, query: str, top_k: int = 12) -> list[tuple[str, float]]:
        """Return the *top_k* images that best match the text *query*.

        Both English and Chinese queries are supported (English typically
        yields higher accuracy with the default CLIP model).
        """
        self._require_index()
        query_emb = self._encode_text(query)
        return self._top_k(query_emb, top_k)

    def search_by_image(self, image: "str | Image.Image", top_k: int = 12) -> list[tuple[str, float]]:
        """Return the *top_k* images most similar to the given reference image.

        Parameters
        ----------
        image:
            Either a file path (``str``) or an already-loaded ``PIL.Image``.
        """
        self._require_index()
        if isinstance(image, str):
            image = Image.open(image)
        image = image.convert("RGB")
        inputs = self.processor(images=image, return_tensors="pt")
        with torch.no_grad():
            emb = self.model.get_image_features(**inputs)
        emb = emb / emb.norm(dim=-1, keepdim=True)
        query_emb = emb.squeeze().numpy().astype(np.float32)
        return self._top_k(query_emb, top_k)

    def search_by_filename(self, keyword: str) -> list[tuple[str, float]]:
        """Return all indexed images whose filename contains *keyword* (case-insensitive)."""
        self._require_index()
        kw = keyword.lower().strip()
        results = [
            (p, 1.0)
            for p in self.image_paths
            if kw in os.path.basename(p).lower()
        ]
        return results

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def is_indexed(self) -> bool:
        return len(self.image_paths) > 0

    @property
    def count(self) -> int:
        return len(self.image_paths)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _require_index(self) -> None:
        if self._embeddings is None or len(self._embeddings) == 0:
            raise RuntimeError("没有已索引的图片，请先索引目录。")

    def _encode_image_file(self, path: str) -> np.ndarray:
        image = Image.open(path).convert("RGB")
        inputs = self.processor(images=image, return_tensors="pt")
        with torch.no_grad():
            emb = self.model.get_image_features(**inputs)
        emb = emb / emb.norm(dim=-1, keepdim=True)
        return emb.squeeze().numpy().astype(np.float32)

    def _encode_text(self, text: str) -> np.ndarray:
        inputs = self.processor(text=[text], return_tensors="pt", padding=True)
        with torch.no_grad():
            emb = self.model.get_text_features(**inputs)
        emb = emb / emb.norm(dim=-1, keepdim=True)
        return emb.squeeze().numpy().astype(np.float32)

    def _top_k(self, query_emb: np.ndarray, top_k: int) -> list[tuple[str, float]]:
        similarities: np.ndarray = self._embeddings @ query_emb  # (N,)
        top_k = min(top_k, len(similarities))
        indices = np.argsort(similarities)[::-1][:top_k]
        return [(self.image_paths[i], float(similarities[i])) for i in indices]
