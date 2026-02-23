"""
文件监控服务模块
"""
import time
import threading
from queue import Queue
from pathlib import Path
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent
from src.config import config
from src.utils.logger import logger
from src.utils.file_utils import FileUtils
from src.services.index_service import IndexService


class ImageFileHandler(FileSystemEventHandler):
    """图片文件事件处理器"""

    def __init__(self, event_queue: Queue):
        super().__init__()
        self.event_queue = event_queue
        self.last_event_time = {}  # 防抖动

    def _should_process(self, file_path: str) -> bool:
        """判断是否应该处理该文件"""
        # 检查是否为图片文件
        if not FileUtils.is_image_file(file_path):
            return False

        # 防抖动：同一文件在短时间内只处理一次
        debounce_seconds = config.get('monitor.debounce_seconds', 2)
        current_time = time.time()
        last_time = self.last_event_time.get(file_path, 0)

        if current_time - last_time < debounce_seconds:
            return False

        self.last_event_time[file_path] = current_time
        return True

    def on_created(self, event: FileSystemEvent):
        """文件创建事件"""
        if not event.is_directory and self._should_process(event.src_path):
            logger.info(f"检测到新文件: {event.src_path}")
            self.event_queue.put(('created', event.src_path))

    def on_modified(self, event: FileSystemEvent):
        """文件修改事件"""
        if not event.is_directory and self._should_process(event.src_path):
            logger.info(f"检测到文件修改: {event.src_path}")
            self.event_queue.put(('modified', event.src_path))

    def on_deleted(self, event: FileSystemEvent):
        """文件删除事件"""
        if not event.is_directory and FileUtils.is_image_file(event.src_path):
            logger.info(f"检测到文件删除: {event.src_path}")
            self.event_queue.put(('deleted', event.src_path))

    def on_moved(self, event: FileSystemEvent):
        """文件移动事件"""
        if not event.is_directory:
            if FileUtils.is_image_file(event.src_path):
                logger.info(f"检测到文件移动: {event.src_path} -> {event.dest_path}")
                self.event_queue.put(('deleted', event.src_path))
            if FileUtils.is_image_file(event.dest_path):
                self.event_queue.put(('created', event.dest_path))


class MonitorService:
    """文件监控服务类"""

    def __init__(self):
        self.index_service = IndexService()
        self.observer = None
        self.event_queue = Queue()
        self.processor_thread = None
        self.is_running = False
        self.watch_directory = None

    def start(self, directory: str) -> bool:
        """
        启动文件监控

        Args:
            directory: 监控目录

        Returns:
            是否成功
        """
        try:
            if self.is_running:
                logger.warning("监控服务已在运行")
                return False

            # 验证目录
            if not FileUtils.validate_directory(directory):
                logger.error("目录验证失败")
                return False

            self.watch_directory = directory

            # 创建观察者
            self.observer = Observer()
            event_handler = ImageFileHandler(self.event_queue)
            self.observer.schedule(event_handler, directory, recursive=True)

            # 启动观察者
            self.observer.start()

            # 启动事件处理线程
            self.is_running = True
            self.processor_thread = threading.Thread(target=self._process_events, daemon=True)
            self.processor_thread.start()

            logger.info(f"文件监控已启动: {directory}")
            return True

        except Exception as e:
            logger.error(f"启动文件监控失败: {e}", exc_info=True)
            return False

    def stop(self):
        """停止文件监控"""
        try:
            if not self.is_running:
                logger.warning("监控服务未运行")
                return

            self.is_running = False

            # 停止观察者
            if self.observer:
                self.observer.stop()
                self.observer.join(timeout=5)

            # 等待处理线程结束
            if self.processor_thread:
                self.processor_thread.join(timeout=5)

            logger.info("文件监控已停止")

        except Exception as e:
            logger.error(f"停止文件监控失败: {e}", exc_info=True)

    def _process_events(self):
        """处理文件事件（批量处理）"""
        batch_size = config.get('monitor.batch_size', 10)
        batch_interval = config.get('monitor.batch_interval', 5)

        event_batch = []
        last_process_time = time.time()

        while self.is_running:
            try:
                # 获取事件（非阻塞）
                try:
                    event = self.event_queue.get(timeout=1)
                    event_batch.append(event)
                except:
                    pass

                # 判断是否应该处理批次
                current_time = time.time()
                should_process = (
                    len(event_batch) >= batch_size or
                    (event_batch and current_time - last_process_time >= batch_interval)
                )

                if should_process:
                    self._process_batch(event_batch)
                    event_batch.clear()
                    last_process_time = current_time

            except Exception as e:
                logger.error(f"处理事件失败: {e}", exc_info=True)

        # 处理剩余事件
        if event_batch:
            self._process_batch(event_batch)

    def _process_batch(self, events: list):
        """批量处理事件"""
        if not events:
            return

        logger.info(f"开始处理 {len(events)} 个文件事件")

        for event_type, file_path in events:
            try:
                if event_type == 'created':
                    self.index_service.add_image(file_path)
                elif event_type == 'modified':
                    self.index_service.update_image(file_path)
                elif event_type == 'deleted':
                    self.index_service.remove_image(file_path)

            except Exception as e:
                logger.error(f"处理事件失败 {event_type} {file_path}: {e}", exc_info=True)

        # 保存索引
        self.index_service.faiss_index.save_index()
        logger.info("批次处理完成，索引已保存")

    def is_monitoring(self) -> bool:
        """检查是否正在监控"""
        return self.is_running

    def get_watch_directory(self) -> str:
        """获取监控目录"""
        return self.watch_directory
