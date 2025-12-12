from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Iterable, List, Optional

from PySide6.QtCore import QObject, Signal, Slot

from models.models import VideoTask
from services.youtube_service import YouTubeUploader


class UploadWorker(QObject):
    log = Signal(str)
    task_started = Signal(str)
    task_finished = Signal(str, bool, str)
    finished = Signal()

    def __init__(self, uploader: YouTubeUploader):
        super().__init__()
        self.uploader = uploader
        self._tasks: List[VideoTask] = []
        self._stop_event = threading.Event()

    def set_tasks(self, tasks: Iterable[VideoTask]) -> None:
        self._tasks = list(tasks)

    def stop(self) -> None:
        self._stop_event.set()

    @Slot()
    def process(self) -> None:
        if not self._tasks:
            self.log.emit("Không có video nào để xử lý")
            self.finished.emit()
            return

        self._stop_event.clear()
        
        # Nhóm các video theo thời gian (trong vòng 1 phút được coi là cùng thời gian)
        time_groups = self._group_by_time(self._tasks)
        
        for publish_time, tasks_group in time_groups.items():
            if self._stop_event.is_set():
                break
            
            # Chờ đến thời gian publish
            self._wait_until(publish_time)
            
            if self._stop_event.is_set():
                break
            
            # Nếu chỉ có 1 video, upload tuần tự như cũ
            if len(tasks_group) == 1:
                self._upload_single_task(tasks_group[0])
            else:
                # Nếu có nhiều video cùng thời gian, upload song song
                self.log.emit(f"Bắt đầu upload {len(tasks_group)} video cùng lúc lúc {publish_time.strftime('%H:%M')}")
                self._upload_parallel(tasks_group)
        
        self.finished.emit()

    def _group_by_time(self, tasks: List[VideoTask]) -> dict[datetime, List[VideoTask]]:
        """Nhóm các video theo thời gian (trong vòng 1 phút được coi là cùng thời gian)"""
        groups: dict[datetime, List[VideoTask]] = defaultdict(list)
        
        for task in tasks:
            # Làm tròn xuống phút gần nhất
            rounded_time = task.publish_at.replace(second=0, microsecond=0)
            groups[rounded_time].append(task)
        
        # Sắp xếp theo thời gian
        return dict(sorted(groups.items()))

    def _upload_single_task(self, task: VideoTask) -> None:
        """Upload một video đơn lẻ"""
        self.task_started.emit(task.title)
        try:
            response = self.uploader.upload(task)
            video_id = response.get("id") if isinstance(response, dict) else ""
            self.task_finished.emit(task.title, True, video_id or "")
        except Exception as exc:
            self.log.emit(f"Lỗi khi upload {task.title}: {exc}")
            self.task_finished.emit(task.title, False, "")

    def _upload_parallel(self, tasks: List[VideoTask]) -> None:
        """Upload nhiều video song song cùng lúc"""
        threads: List[threading.Thread] = []
        
        for task in tasks:
            if self._stop_event.is_set():
                break
            
            thread = threading.Thread(
                target=self._upload_task_in_thread,
                args=(task,),
                daemon=True
            )
            thread.start()
            threads.append(thread)
            # Delay nhỏ giữa các thread để tránh quá tải
            time.sleep(0.5)
        
        # Đợi tất cả thread hoàn thành
        for thread in threads:
            thread.join()

    def _upload_task_in_thread(self, task: VideoTask) -> None:
        """Upload task trong thread riêng"""
        self.task_started.emit(task.title)
        try:
            # Dùng chung uploader nhưng mỗi thread sẽ tự authorize nếu cần
            # YouTube API hỗ trợ multiple concurrent requests từ cùng account
            response = self.uploader.upload(task)
            video_id = response.get("id") if isinstance(response, dict) else ""
            self.task_finished.emit(task.title, True, video_id or "")
        except Exception as exc:
            self.log.emit(f"Lỗi khi upload {task.title}: {exc}")
            self.task_finished.emit(task.title, False, "")

    def _wait_until(self, target: datetime) -> None:
        while not self._stop_event.is_set():
            now = datetime.now(target.tzinfo)
            remaining = (target - now).total_seconds()
            if remaining <= 0:
                return
            sleep_for = min(remaining, 30)
            time.sleep(max(1, sleep_for))
