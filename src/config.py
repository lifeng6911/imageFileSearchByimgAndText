"""
配置管理模块
"""
import os
import yaml
from pathlib import Path
from typing import Any, Dict


class Config:
    """配置管理类（单例模式）"""

    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._config is None:
            self.load_config()

    def load_config(self, config_path: str = None):
        """加载配置文件"""
        if config_path is None:
            # 获取项目根目录
            root_dir = Path(__file__).parent.parent
            config_path = root_dir / "config" / "config.yaml"

        with open(config_path, 'r', encoding='utf-8') as f:
            self._config = yaml.safe_load(f)

        # 确保必要的目录存在
        self._ensure_directories()

    def _ensure_directories(self):
        """确保必要的目录存在"""
        root_dir = Path(__file__).parent.parent

        dirs = [
            root_dir / "data" / "index",
            root_dir / "data" / "models",
            root_dir / "data" / "logs",
        ]

        for dir_path in dirs:
            dir_path.mkdir(parents=True, exist_ok=True)

    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置项
        支持点号分隔的嵌套键，如: model.name
        """
        keys = key.split('.')
        value = self._config

        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
                if value is None:
                    return default
            else:
                return default

        return value

    def set(self, key: str, value: Any):
        """
        设置配置项
        支持点号分隔的嵌套键
        """
        keys = key.split('.')
        config = self._config

        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]

        config[keys[-1]] = value

    def save(self, config_path: str = None):
        """保存配置到文件"""
        if config_path is None:
            root_dir = Path(__file__).parent.parent
            config_path = root_dir / "config" / "config.yaml"

        with open(config_path, 'w', encoding='utf-8') as f:
            yaml.dump(self._config, f, allow_unicode=True, default_flow_style=False)

    def get_root_dir(self) -> Path:
        """获取项目根目录"""
        return Path(__file__).parent.parent

    def get_data_dir(self) -> Path:
        """获取数据目录"""
        return self.get_root_dir() / "data"

    def get_index_dir(self) -> Path:
        """获取索引目录"""
        return self.get_data_dir() / "index"

    def get_models_dir(self) -> Path:
        """获取模型目录"""
        # 方案A优化：支持从配置文件读取模型路径
        model_path = self.get('model.local_path')
        if model_path:
            # 如果配置了本地模型路径，使用配置的路径
            abs_path = self.get_root_dir() / model_path
            return abs_path
        # 否则使用默认路径
        return self.get_data_dir() / "models"

    def get_logs_dir(self) -> Path:
        """获取日志目录"""
        return self.get_data_dir() / "logs"


# 全局配置实例
config = Config()
