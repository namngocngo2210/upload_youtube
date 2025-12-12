from __future__ import annotations

import time
from typing import Iterable, List

from PySide6.QtCore import QObject, Signal, Slot

from models.models import AccountConfig, VideoTask
from services.logger import logger
from services.youtube_service import YouTubeUploader

# Delay between uploads to avoid rate limiting (seconds)
UPLOAD_DELAY = 3


class UploadWorker(QObject):
    """Worker for video uploads - processes each video sequentially"""
    
    # Signals
    log = Signal(str)
    task_started = Signal(str)
    task_finished = Signal(str, bool, str)  # title, success, video_id
    task_progress = Signal(str, int)  # title, progress_percent
    finished = Signal()

    def __init__(self, account: AccountConfig) -> None:
        super().__init__()
        self.account = account
        self._tasks: List[VideoTask] = []
        self._stopped = False

    def set_tasks(self, tasks: Iterable[VideoTask]) -> None:
        """Set the list of tasks to process"""
        self._tasks = list(tasks)

    def stop(self) -> None:
        """Request the worker to stop"""
        self._stopped = True
        logger.info("Stop requested for upload worker")

    @Slot()
    def process(self) -> None:
        """Process all videos sequentially - upload immediately with scheduled publish time"""
        if not self._tasks:
            self.log.emit("Không có video nào để xử lý")
            self.finished.emit()
            return

        self._stopped = False
        
        # Validate tasks
        valid_tasks = self._validate_tasks(self._tasks)
        if not valid_tasks:
            self.log.emit("Không có video hợp lệ để upload")
            self.finished.emit()
            return
        
        total = len(valid_tasks)
        self.log.emit(f"Bắt đầu upload {total} video")
        
        # Process each video one by one
        for idx, task in enumerate(valid_tasks, 1):
            if self._stopped:
                self.log.emit("Đã dừng theo yêu cầu")
                break
            
            self._upload_task(task, idx, total)
            
            # Delay between uploads (except for last one)
            if idx < total and not self._stopped:
                time.sleep(UPLOAD_DELAY)
        
        self.finished.emit()

    def _validate_tasks(self, tasks: List[VideoTask]) -> List[VideoTask]:
        """Filter out invalid tasks"""
        valid = []
        for task in tasks:
            if not task.video_path.exists():
                self.log.emit(f"⚠️ Bỏ qua '{task.title}': file không tồn tại")
                logger.warning(f"Skipping '{task.title}': file not found at {task.video_path}")
                continue
            valid.append(task)
        return valid

    def _upload_task(self, task: VideoTask, current: int, total: int) -> None:
        """Upload a single video"""
        self.task_started.emit(task.title)
        self.log.emit(f"[{current}/{total}] Đang upload: {task.title}")
        self.log.emit(f"    → Publish lúc: {task.publish_at.strftime('%d-%m-%Y %H:%M')}")
        
        try:
            uploader = YouTubeUploader.from_account(self.account)
            uploader.ensure_authorized()
            
            response = uploader.upload(
                task,
                progress_callback=lambda p: self.task_progress.emit(task.title, p)
            )
            
            video_id = response.get("id", "") if isinstance(response, dict) else ""
            self.task_finished.emit(task.title, True, video_id)
            self.log.emit(f"✓ Hoàn tất: {task.title} (ID: {video_id})")
            logger.info(f"Uploaded: {task.title} (ID: {video_id})")
            
        except Exception as exc:
            self.log.emit(f"✗ Lỗi upload {task.title}: {exc}")
            logger.error(f"Failed to upload {task.title}: {exc}", exc_info=True)
            self.task_finished.emit(task.title, False, "")
