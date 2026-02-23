"""
CLIP模型封装模块
"""
import torch
import numpy as np
from PIL import Image
from typing import List, Union
from src.config import config
from src.utils.logger import logger

try:
    import clip
    OPENAI_CLIP_AVAILABLE = True
except ImportError:
    OPENAI_CLIP_AVAILABLE = False

try:
    from transformers import ChineseCLIPProcessor, ChineseCLIPModel as HFChineseCLIPModel
    CHINESE_CLIP_AVAILABLE = True
except ImportError:
    CHINESE_CLIP_AVAILABLE = False


class CLIPModel:
    """CLIP模型封装类（单例模式）"""

    _instance = None
    _model = None
    _preprocess = None
    _processor = None
    _device = None
    _model_type = None  # 'openai' or 'chinese'

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._model is None:
            self.load_model()

    def load_model(self):
        """加载CLIP模型"""
        try:
            model_name = config.get('model.name', 'ViT-B/32')
            device_config = config.get('model.device', 'auto')

            # 自动选择设备
            if device_config == 'auto':
                self._device = "cuda" if torch.cuda.is_available() else "cpu"
            else:
                self._device = device_config

            logger.info(f"正在加载CLIP模型: {model_name}, 设备: {self._device}")

            # 判断是否使用 Chinese-CLIP
            if 'chinese' in model_name.lower() or model_name.startswith('OFA-Sys/'):
                self._load_chinese_clip(model_name)
            else:
                self._load_openai_clip(model_name)

            logger.info(f"CLIP模型加载成功，类型: {self._model_type}")

        except Exception as e:
            logger.error(f"CLIP模型加载失败: {e}", exc_info=True)
            raise

    def _load_openai_clip(self, model_name: str):
        """加载 OpenAI CLIP 模型"""
        if not OPENAI_CLIP_AVAILABLE:
            raise ImportError("OpenAI CLIP not available. Please install: pip install openai-clip")

        import clip
        self._model, self._preprocess = clip.load(
            model_name,
            device=self._device,
            download_root=str(config.get_models_dir())
        )
        self._model.eval()
        self._model_type = 'openai'

    def _load_chinese_clip(self, model_name: str):
        """加载 Chinese-CLIP 模型"""
        if not CHINESE_CLIP_AVAILABLE:
            raise ImportError("Chinese-CLIP not available. Please install: pip install transformers")

        # 方案A优化：直接使用本地模型路径
        model_path = config.get_models_dir()

        # 确保路径存在
        if not model_path.exists():
            raise FileNotFoundError(f"模型路径不存在: {model_path}")

        logger.info(f"从本地路径加载 Chinese-CLIP: {model_path}")
        logger.info(f"模型路径是否存在: {model_path.exists()}")

        # 检查必要的配置文件
        required_files = ['config.json', 'preprocessor_config.json']
        for file in required_files:
            file_path = model_path / file
            if not file_path.exists():
                logger.error(f"缺少必要文件: {file_path}")
                raise FileNotFoundError(f"模型文件不完整，缺少: {file}")

        try:
            self._processor = ChineseCLIPProcessor.from_pretrained(
                str(model_path),
                local_files_only=True
            )
            self._model = HFChineseCLIPModel.from_pretrained(
                str(model_path),
                local_files_only=True
            ).to(self._device)
            self._model.eval()
            self._model_type = 'chinese'
            logger.info("Chinese-CLIP 模型加载成功")
        except Exception as e:
            logger.error(f"模型加载失败: {e}", exc_info=True)
            raise

    def encode_image(self, image: Union[str, Image.Image]) -> np.ndarray:
        """
        对单张图片进行编码

        Args:
            image: 图片路径或PIL Image对象

        Returns:
            归一化的特征向量
        """
        try:
            # 加载图片
            if isinstance(image, str):
                image = Image.open(image).convert('RGB')

            with torch.no_grad():
                if self._model_type == 'chinese':
                    # Chinese-CLIP 使用 processor
                    inputs = self._processor(images=image, return_tensors="pt")
                    inputs = {k: v.to(self._device) for k, v in inputs.items()}
                    outputs = self._model.get_image_features(**inputs)
                    # Chinese-CLIP 返回 BaseModelOutputWithPooling，需要提取 pooler_output
                    image_features = outputs.pooler_output if hasattr(outputs, 'pooler_output') else outputs[1]
                else:
                    # OpenAI CLIP
                    image_input = self._preprocess(image).unsqueeze(0).to(self._device)
                    image_features = self._model.encode_image(image_input)

                # 归一化
                if config.get('faiss.normalize', True):
                    image_features = image_features / image_features.norm(dim=-1, keepdim=True)

            # 转换为numpy数组
            return image_features.cpu().numpy().astype('float32')[0]

        except Exception as e:
            logger.error(f"图片编码失败: {e}", exc_info=True)
            return None

    def encode_images_batch(self, images: List[Union[str, Image.Image]]) -> np.ndarray:
        """
        批量编码图片

        Args:
            images: 图片路径列表或PIL Image对象列表

        Returns:
            归一化的特征向量数组 (N, D)
        """
        try:
            batch_size = config.get('model.batch_size', 32)
            all_features = []

            for i in range(0, len(images), batch_size):
                batch = images[i:i + batch_size]
                batch_images = []

                # 加载图片
                for img in batch:
                    if isinstance(img, str):
                        img = Image.open(img).convert('RGB')
                    batch_images.append(img)

                with torch.no_grad():
                    if self._model_type == 'chinese':
                        # Chinese-CLIP 批量处理
                        inputs = self._processor(images=batch_images, return_tensors="pt")
                        inputs = {k: v.to(self._device) for k, v in inputs.items()}
                        outputs = self._model.get_image_features(**inputs)
                        # Chinese-CLIP 返回 BaseModelOutputWithPooling，需要提取 pooler_output
                        batch_features = outputs.pooler_output if hasattr(outputs, 'pooler_output') else outputs[1]
                    else:
                        # OpenAI CLIP 批量处理
                        batch_tensors = [self._preprocess(img) for img in batch_images]
                        batch_input = torch.stack(batch_tensors).to(self._device)
                        batch_features = self._model.encode_image(batch_input)

                    # 归一化
                    if config.get('faiss.normalize', True):
                        batch_features = batch_features / batch_features.norm(dim=-1, keepdim=True)

                all_features.append(batch_features.cpu().numpy().astype('float32'))

            # 合并所有批次
            return np.vstack(all_features)

        except Exception as e:
            logger.error(f"批量图片编码失败: {e}", exc_info=True)
            return None

    def encode_text(self, text: str) -> np.ndarray:
        """
        对文本进行编码

        Args:
            text: 文本描述

        Returns:
            归一化的特征向量
        """
        try:
            with torch.no_grad():
                if self._model_type == 'chinese':
                    # Chinese-CLIP 使用 processor
                    inputs = self._processor(text=[text], return_tensors="pt", padding=True)
                    inputs = {k: v.to(self._device) for k, v in inputs.items()}
                    outputs = self._model.get_text_features(**inputs)
                    # Chinese-CLIP 返回 BaseModelOutputWithPooling，需要提取 pooler_output
                    text_features = outputs.pooler_output if hasattr(outputs, 'pooler_output') else outputs[1]
                else:
                    # OpenAI CLIP
                    import clip
                    text_input = clip.tokenize([text]).to(self._device)
                    text_features = self._model.encode_text(text_input)

                # 归一化
                if config.get('faiss.normalize', True):
                    text_features = text_features / text_features.norm(dim=-1, keepdim=True)

            # 转换为numpy数组
            return text_features.cpu().numpy().astype('float32')[0]

        except Exception as e:
            logger.error(f"文本编码失败: {e}", exc_info=True)
            return None

    def encode_texts_batch(self, texts: List[str]) -> np.ndarray:
        """
        批量编码文本

        Args:
            texts: 文本列表

        Returns:
            归一化的特征向量数组 (N, D)
        """
        try:
            with torch.no_grad():
                if self._model_type == 'chinese':
                    # Chinese-CLIP 批量处理
                    inputs = self._processor(text=texts, return_tensors="pt", padding=True)
                    inputs = {k: v.to(self._device) for k, v in inputs.items()}
                    outputs = self._model.get_text_features(**inputs)
                    # Chinese-CLIP 返回 BaseModelOutputWithPooling，需要提取 pooler_output
                    text_features = outputs.pooler_output if hasattr(outputs, 'pooler_output') else outputs[1]
                else:
                    # OpenAI CLIP 批量处理
                    import clip
                    text_inputs = clip.tokenize(texts).to(self._device)
                    text_features = self._model.encode_text(text_inputs)

                # 归一化
                if config.get('faiss.normalize', True):
                    text_features = text_features / text_features.norm(dim=-1, keepdim=True)

            # 转换为numpy数组
            return text_features.cpu().numpy().astype('float32')

        except Exception as e:
            logger.error(f"批量文本编码失败: {e}", exc_info=True)
            return None

    def get_embedding_dim(self) -> int:
        """获取嵌入向量维度"""
        if self._model is None:
            return 512  # 默认维度

        # 如果是Chinese-CLIP模型，直接返回768维
        if self._model_type == 'chinese':
            return 768

        # 根据模型名称返回维度
        model_name = config.get('model.name', 'ViT-B/32')
        if 'ViT-L' in model_name:
            return 768
        else:
            return 512

    def get_device(self) -> str:
        """获取当前设备"""
        return self._device

    def is_loaded(self) -> bool:
        """检查模型是否已加载"""
        return self._model is not None
