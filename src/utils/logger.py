"""
日志工具模块
"""
import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from src.config import config


class Logger:
    """日志管理类（单例模式）"""

    _instance = None
    _logger = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._logger is None:
            self._setup_logger()

    def _setup_logger(self):
        """配置日志"""
        self._logger = logging.getLogger("ImageSearchAI")

        # 设置日志级别
        level = config.get('logging.level', 'INFO')
        self._logger.setLevel(getattr(logging, level))

        # 清除已有的处理器
        self._logger.handlers.clear()

        # 控制台处理器
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.INFO)
        console_formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        console_handler.setFormatter(console_formatter)
        self._logger.addHandler(console_handler)

        # 文件处理器
        log_file = config.get_logs_dir() / "app.log"
        max_size = config.get('logging.max_size', 10485760)
        backup_count = config.get('logging.backup_count', 5)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_size,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        self._logger.addHandler(file_handler)

    def debug(self, message: str):
        """调试日志"""
        self._logger.debug(message)

    def info(self, message: str):
        """信息日志"""
        self._logger.info(message)

    def warning(self, message: str):
        """警告日志"""
        self._logger.warning(message)

    def error(self, message: str, exc_info=False):
        """错误日志"""
        self._logger.error(message, exc_info=exc_info)

    def critical(self, message: str, exc_info=False):
        """严重错误日志"""
        self._logger.critical(message, exc_info=exc_info)


# 全局日志实例
logger = Logger()
