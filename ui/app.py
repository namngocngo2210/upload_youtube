from __future__ import annotations

import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import List

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QThread
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config import (
    WINDOW_WIDTH,
    WINDOW_HEIGHT,
    SIDEBAR_WIDTH,
    COL_WIDTH_TITLE,
    COL_WIDTH_DESCRIPTION,
    COL_WIDTH_PUBLISH_TIME,
    COL_WIDTH_STATUS,
    LOG_MAX_LINES,
    DATE_DISPLAY_FORMAT,
)
from database.database import load_accounts, save_account
from models.models import AccountConfig, VideoTask
from services.account_manager import delete_account
from services.excel_loader import load_tasks_from_excel
from services.logger import logger
from services.scheduler import UploadWorker
from ui.account_dialog import AccountDialog


class TaskTableModel(QAbstractTableModel):
    """Table model for displaying video tasks"""
    
    HEADERS = ["Tiêu đề", "Mô tả", "Thời gian xuất bản", "Trạng thái", "Tiến độ"]
    
    COL_TITLE = 0
    COL_DESCRIPTION = 1
    COL_PUBLISH_TIME = 2
    COL_STATUS = 3
    COL_PROGRESS = 4

    def __init__(self) -> None:
        super().__init__()
        self.rows: List[dict] = []

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return len(self.rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:
        return len(self.HEADERS)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.EditRole):
            return None
        
        row = self.rows[index.row()]
        col = index.column()
        task: VideoTask = row["task"]
        
        if col == self.COL_TITLE:
            return task.title
        if col == self.COL_DESCRIPTION:
            return task.description[:100] + "..." if len(task.description) > 100 else task.description
        if col == self.COL_PUBLISH_TIME:
            return task.publish_at.strftime(DATE_DISPLAY_FORMAT)
        if col == self.COL_STATUS:
            return row.get("status", "Chờ")
        if col == self.COL_PROGRESS:
            progress = row.get("progress", 0)
            return f"{progress}%" if progress > 0 else ""
        
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole
    ):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.HEADERS[section] if section < len(self.HEADERS) else None
        return str(section + 1)

    def set_tasks(self, tasks: List[VideoTask]) -> None:
        """Set all tasks, resetting the model"""
        self.beginResetModel()
        self.rows = [{"task": task, "status": "Chờ", "progress": 0} for task in tasks]
        self.endResetModel()

    def update_status(self, title: str, status: str) -> None:
        """Update status for a task by title"""
        for row_idx, row in enumerate(self.rows):
            if row["task"].title == title:
                row["status"] = status
                self._emit_row_changed(row_idx)
                break

    def update_progress(self, title: str, progress: int) -> None:
        """Update progress for a task by title"""
        for row_idx, row in enumerate(self.rows):
            if row["task"].title == title:
                row["progress"] = progress
                self._emit_row_changed(row_idx)
                break

    def _emit_row_changed(self, row_idx: int) -> None:
        """Emit dataChanged for entire row"""
        top_left = self.index(row_idx, 0)
        bottom_right = self.index(row_idx, len(self.HEADERS) - 1)
        self.dataChanged.emit(top_left, bottom_right, [Qt.DisplayRole])


class MainWindow(QMainWindow):
    """Main application window"""
    
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Youtube Upload")
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

        self.accounts: List[AccountConfig] = []
        self.current_account: AccountConfig | None = None
        self.account_tasks: dict[str, List[VideoTask]] = defaultdict(list)
        self.account_excel_files: dict[str, Path] = {}
        self.account_video_folders: dict[str, Path] = {}  # Video folder per account

        self.thread: QThread | None = None
        self.worker: UploadWorker | None = None

        self.table_model = TaskTableModel()

        self._setup_ui()
        self._load_accounts()
        
        logger.info("Application started")

    def _setup_ui(self) -> None:
        """Setup the main UI layout"""
        central = QWidget(self)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        sidebar = self._create_sidebar()
        splitter.addWidget(sidebar)

        content = self._create_content()
        splitter.addWidget(content)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([SIDEBAR_WIDTH, WINDOW_WIDTH - SIDEBAR_WIDTH])

        self.setCentralWidget(central)

    def _create_sidebar(self) -> QWidget:
        """Create the account sidebar"""
        sidebar = QWidget()
        layout = QVBoxLayout(sidebar)

        title = QLabel("Tài khoản YouTube")
        title.setStyleSheet("font-weight: bold; font-size: 14px; padding: 5px;")
        layout.addWidget(title)

        self.account_list = QListWidget()
        self.account_list.itemClicked.connect(self._on_account_selected)
        layout.addWidget(self.account_list)

        btn_add = QPushButton("Thêm tài khoản")
        btn_add.clicked.connect(self._add_account)
        layout.addWidget(btn_add)

        btn_edit = QPushButton("Sửa tài khoản")
        btn_edit.clicked.connect(self._edit_account)
        layout.addWidget(btn_edit)

        btn_delete = QPushButton("Xóa tài khoản")
        btn_delete.clicked.connect(self._delete_account)
        layout.addWidget(btn_delete)

        return sidebar

    def _create_content(self) -> QWidget:
        """Create the main content area"""
        content = QWidget()
        layout = QVBoxLayout(content)

        # Video folder selection row
        folder_row = QHBoxLayout()
        self.folder_label = QLabel("Chưa chọn thư mục video")
        self.btn_choose_folder = QPushButton("Chọn thư mục Video")
        self.btn_choose_folder.clicked.connect(self._choose_video_folder)
        folder_row.addWidget(self.folder_label, stretch=1)
        folder_row.addWidget(self.btn_choose_folder)
        layout.addLayout(folder_row)

        # File selection row
        file_row = QHBoxLayout()
        self.file_label = QLabel("Chưa chọn file Excel")
        self.btn_choose = QPushButton("Chọn file Excel")
        self.btn_choose.clicked.connect(self.choose_file)
        file_row.addWidget(self.file_label, stretch=1)
        file_row.addWidget(self.btn_choose)
        layout.addLayout(file_row)

        # Task table
        self.table = QTableView()
        self.table.setModel(self.table_model)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        
        # Set column widths from config
        self.table.setColumnWidth(TaskTableModel.COL_TITLE, COL_WIDTH_TITLE)
        self.table.setColumnWidth(TaskTableModel.COL_DESCRIPTION, COL_WIDTH_DESCRIPTION)
        self.table.setColumnWidth(TaskTableModel.COL_PUBLISH_TIME, COL_WIDTH_PUBLISH_TIME)
        self.table.setColumnWidth(TaskTableModel.COL_STATUS, COL_WIDTH_STATUS)
        self.table.setColumnWidth(TaskTableModel.COL_PROGRESS, 80)
        
        layout.addWidget(self.table)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(True)
        layout.addWidget(self.progress_bar)

        # Log box
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(150)
        layout.addWidget(QLabel("Nhật ký"))
        layout.addWidget(self.log_box)

        # Control buttons
        button_row = QHBoxLayout()
        self.btn_start = QPushButton("Bắt đầu lịch")
        self.btn_start.clicked.connect(self.start_schedule)
        self.btn_stop = QPushButton("Dừng")
        self.btn_stop.clicked.connect(self.stop_schedule)
        self.btn_stop.setEnabled(False)
        button_row.addWidget(self.btn_start)
        button_row.addWidget(self.btn_stop)
        button_row.addStretch()
        layout.addLayout(button_row)

        return content

    def _load_accounts(self) -> None:
        """Load accounts from database"""
        try:
            self.accounts = load_accounts()
            self._refresh_account_list()
            if self.accounts:
                self.account_list.setCurrentRow(0)
                self._on_account_selected(self.account_list.item(0))
        except Exception as exc:
            self._append_log(f"Lỗi khi nạp tài khoản: {exc}")
            logger.error(f"Failed to load accounts: {exc}", exc_info=True)

    def _refresh_account_list(self) -> None:
        """Refresh the account list widget"""
        self.account_list.clear()
        for account in self.accounts:
            item = QListWidgetItem(account.name)
            item.setData(Qt.UserRole, account)
            self.account_list.addItem(item)

    def _on_account_selected(self, item: QListWidgetItem | None) -> None:
        """Handle account selection"""
        if not item:
            return
        
        account: AccountConfig = item.data(Qt.UserRole)
        self.current_account = account
        self._append_log(f"Đã chọn tài khoản: {account.name}")

        tasks = self.account_tasks.get(account.name, [])
        self.table_model.set_tasks(tasks)

        # Update Excel file label
        excel_file = self.account_excel_files.get(account.name)
        if excel_file:
            self.file_label.setText(f"File Excel: {excel_file.name}")
        else:
            self.file_label.setText("Chưa chọn file Excel cho tài khoản này")

        # Update video folder label
        video_folder = self.account_video_folders.get(account.name)
        if video_folder:
            self.folder_label.setText(f"Thư mục Video: {video_folder}")
        else:
            self.folder_label.setText("Chưa chọn thư mục video")

    def _add_account(self) -> None:
        """Show dialog to add new account"""
        dialog = AccountDialog(self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            account = dialog.get_account()
            if account:
                save_account(account)
                self.accounts = load_accounts()
                self._refresh_account_list()
                self.account_list.setCurrentRow(len(self.accounts) - 1)
                self._append_log(f"Đã thêm tài khoản: {account.name}")
                logger.info(f"Added account: {account.name}")

    def _edit_account(self) -> None:
        """Show dialog to edit selected account"""
        item = self.account_list.currentItem()
        if not item:
            QMessageBox.information(self, "Thông báo", "Hãy chọn tài khoản cần sửa")
            return

        account: AccountConfig = item.data(Qt.UserRole)
        dialog = AccountDialog(self, account)
        
        if dialog.exec() == dialog.DialogCode.Accepted:
            new_account = dialog.get_account()
            if new_account:
                old_name = account.name
                if old_name != new_account.name:
                    # Delete old account and migrate data
                    delete_account(old_name)
                    self.account_tasks[new_account.name] = self.account_tasks.pop(old_name, [])
                    self.account_excel_files[new_account.name] = self.account_excel_files.pop(
                        old_name, None
                    )
                
                save_account(new_account)
                self.accounts = load_accounts()
                self._refresh_account_list()
                
                # Re-select edited account
                for idx, acc in enumerate(self.accounts):
                    if acc.name == new_account.name:
                        self.account_list.setCurrentRow(idx)
                        break
                
                self._append_log(f"Đã cập nhật tài khoản: {new_account.name}")
                logger.info(f"Updated account: {new_account.name}")

    def _delete_account(self) -> None:
        """Delete selected account"""
        item = self.account_list.currentItem()
        if not item:
            QMessageBox.information(self, "Thông báo", "Hãy chọn tài khoản cần xóa")
            return

        account: AccountConfig = item.data(Qt.UserRole)
        ret = QMessageBox.question(
            self,
            "Xác nhận",
            f"Bạn có chắc muốn xóa tài khoản '{account.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        
        if ret == QMessageBox.StandardButton.Yes:
            delete_account(account.name)
            self.account_tasks.pop(account.name, None)
            self.account_excel_files.pop(account.name, None)
            self.account_video_folders.pop(account.name, None)
            self.accounts = load_accounts()
            self._refresh_account_list()
            
            if self.accounts:
                self.account_list.setCurrentRow(0)
            else:
                self.current_account = None
                self.table_model.set_tasks([])
                self.file_label.setText("Chưa chọn file Excel")
                self.folder_label.setText("Chưa chọn thư mục video")
            
            self._append_log(f"Đã xóa tài khoản: {account.name}")
            logger.info(f"Deleted account: {account.name}")

    def _choose_video_folder(self) -> None:
        """Open folder dialog to choose video folder"""
        if not self.current_account:
            QMessageBox.warning(self, "Thông báo", "Hãy chọn tài khoản trước")
            return

        folder = QFileDialog.getExistingDirectory(
            self,
            "Chọn thư mục chứa video",
            str(Path.home()),
        )
        if folder:
            folder_path = Path(folder)
            self.account_video_folders[self.current_account.name] = folder_path
            self.folder_label.setText(f"Thư mục Video: {folder_path}")
            self._append_log(f"Đã chọn thư mục video: {folder_path}")

    def choose_file(self) -> None:
        """Open file dialog to choose Excel file"""
        if not self.current_account:
            QMessageBox.warning(self, "Thông báo", "Hãy chọn tài khoản trước")
            return

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn file Excel",
            str(Path.home()),
            "Excel Files (*.xlsx *.xlsm *.xls)",
        )
        if path:
            self.load_schedule(Path(path))

    def load_schedule(self, file_path: Path) -> None:
        """Load tasks from Excel file"""
        if not self.current_account:
            return

        # Get video folder for this account (optional)
        video_folder = self.account_video_folders.get(self.current_account.name)
        
        try:
            tasks = load_tasks_from_excel(file_path, video_folder)
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi", str(exc))
            logger.error(f"Failed to load Excel: {exc}", exc_info=True)
            return


        # Validate tasks
        valid_tasks = []
        for task in tasks:
            errors = task.validate()
            if errors:
                self._append_log(f"⚠️ '{task.title}': {', '.join(errors)}")
            else:
                valid_tasks.append(task)

        self.account_tasks[self.current_account.name] = valid_tasks
        self.account_excel_files[self.current_account.name] = file_path
        self.file_label.setText(f"File Excel: {file_path.name}")
        self.table_model.set_tasks(valid_tasks)
        self._append_log(f"Đã nạp {len(valid_tasks)} video hợp lệ cho {self.current_account.name}")

    def start_schedule(self) -> None:
        """Start the upload schedule"""
        if not self.current_account:
            QMessageBox.warning(self, "Thiếu tài khoản", "Hãy chọn tài khoản trước")
            return

        tasks = self.account_tasks.get(self.current_account.name, [])
        if not tasks:
            QMessageBox.warning(self, "Thiếu dữ liệu", "Hãy chọn file Excel trước")
            return

        if self.thread and self.thread.isRunning():
            QMessageBox.information(self, "Thông báo", "Lịch đang chạy")
            return

        # Setup worker and thread
        self.thread = QThread()
        self.worker = UploadWorker(self.current_account)
        self.worker.set_tasks(tasks)
        self.worker.moveToThread(self.thread)

        # Connect signals
        self.thread.started.connect(self.worker.process)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.log.connect(self._append_log)
        self.worker.task_started.connect(self._on_task_started)
        self.worker.task_finished.connect(self._on_task_finished)
        self.worker.task_progress.connect(self._on_task_progress)

        self.thread.start()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self._append_log(f"Đã bắt đầu lịch upload cho {self.current_account.name}")
        logger.info(f"Started upload schedule for {self.current_account.name}")

    def stop_schedule(self) -> None:
        """Stop the upload schedule"""
        if self.worker:
            self.worker.stop()
        self._append_log("Yêu cầu dừng lịch")

    def _on_worker_finished(self) -> None:
        """Handle worker completion"""
        self._append_log("Hoàn tất lịch hoặc đã dừng")
        
        if self.thread:
            self.thread.quit()
            self.thread.wait(2000)
            self.thread = None
        
        self.worker = None
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.setVisible(False)

    def _append_log(self, message: str) -> None:
        """Append message to log box with timestamp"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"[{timestamp}] {message}")
        
        # Limit log lines to prevent memory leak
        doc = self.log_box.document()
        if doc.blockCount() > LOG_MAX_LINES:
            cursor = self.log_box.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.movePosition(cursor.MoveOperation.Down, cursor.MoveMode.KeepAnchor, 50)
            cursor.removeSelectedText()

    def _on_task_started(self, title: str) -> None:
        """Handle task started signal"""
        self.table_model.update_status(title, "Đang upload")
        self._append_log(f"Bắt đầu upload: {title}")

    def _on_task_finished(self, title: str, success: bool, video_id: str) -> None:
        """Handle task finished signal"""
        status = "✓ Thành công" if success else "✗ Thất bại"
        self.table_model.update_status(title, status)
        self.table_model.update_progress(title, 100 if success else 0)
        
        msg = f"Hoàn tất {title}"
        if success and video_id:
            msg += f" | Video ID: {video_id}"
        if not success:
            msg += " (xem log)"
        self._append_log(msg)

    def _on_task_progress(self, title: str, progress: int) -> None:
        """Handle task progress signal"""
        self.table_model.update_progress(title, progress)
        self.progress_bar.setValue(progress)


def main() -> None:
    """Application entry point"""
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
