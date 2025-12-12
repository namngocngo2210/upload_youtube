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
    QPushButton,
    QSplitter,
    QTableView,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ui.account_dialog import AccountDialog
from services.account_manager import delete_account, load_accounts
from services.excel_loader import load_tasks_from_excel
from models.models import AccountConfig, VideoTask
from services.scheduler import UploadWorker
from services.youtube_service import YouTubeUploader


class TaskTableModel(QAbstractTableModel):
    headers = ["Tiêu đề", "Mô tả", "Thời gian xuất bản", "Trạng thái"]

    def __init__(self) -> None:
        super().__init__()
        self.rows: List[dict] = []

    def rowCount(self, parent: QModelIndex | None = None) -> int:  # type: ignore[override]
        return len(self.rows)

    def columnCount(self, parent: QModelIndex | None = None) -> int:  # type: ignore[override]
        return len(self.headers)

    def data(self, index: QModelIndex, role: int = Qt.DisplayRole):  # type: ignore[override]
        if not index.isValid() or role not in (Qt.DisplayRole, Qt.EditRole):
            return None
        row = self.rows[index.row()]
        col = index.column()
        task: VideoTask = row["task"]
        if col == 0:
            return task.title
        if col == 1:
            return task.description
        if col == 2:
            return task.publish_at.strftime("%d-%m-%Y %H:%M")
        if col == 3:
            return row.get("status", "Chờ")
        return None

    def headerData(
        self, section: int, orientation: Qt.Orientation, role: int = Qt.DisplayRole
    ):  # type: ignore[override]
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self.headers[section]
        return str(section + 1)

    def set_tasks(self, tasks: List[VideoTask]) -> None:
        self.beginResetModel()
        self.rows = [{"task": task, "status": "Chờ"} for task in tasks]
        self.endResetModel()

    def update_status(self, title: str, status: str) -> None:
        for row_idx, row in enumerate(self.rows):
            if row["task"].title == title:
                row["status"] = status
                top_left = self.index(row_idx, 3)
                bottom_right = self.index(row_idx, 3)
                self.dataChanged.emit(top_left, bottom_right, [Qt.DisplayRole])
                break


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Youtube Upload")
        self.resize(1200, 700)

        self.accounts: List[AccountConfig] = []
        self.current_account: AccountConfig | None = None
        self.account_tasks: dict[str, List[VideoTask]] = defaultdict(list)
        self.account_excel_files: dict[str, Path] = {}

        self.thread: QThread | None = None
        self.worker: UploadWorker | None = None

        self.table_model = TaskTableModel()

        self._setup_ui()
        self._load_accounts()

    def _setup_ui(self) -> None:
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
        splitter.setSizes([250, 950])

        self.setCentralWidget(central)

    def _create_sidebar(self) -> QWidget:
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
        content = QWidget()
        layout = QVBoxLayout(content)

        file_row = QHBoxLayout()
        self.file_label = QLabel("Chưa chọn file Excel")
        self.btn_choose = QPushButton("Chọn file Excel")
        self.btn_choose.clicked.connect(self.choose_file)
        file_row.addWidget(self.file_label, stretch=1)
        file_row.addWidget(self.btn_choose)
        layout.addLayout(file_row)

        self.table = QTableView()
        self.table.setModel(self.table_model)
        self.table_model._table_view = self.table  # Lưu reference để ẩn cột thừa
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        # Đặt độ rộng cột: Tiêu đề (to), Mô tả (to), Thời gian (vừa), Trạng thái (bé)
        self.table.setColumnWidth(0, 250)  # Tiêu đề - to
        self.table.setColumnWidth(1, 300)  # Mô tả - to
        self.table.setColumnWidth(2, 150)  # Thời gian xuất bản - vừa
        self.table.setColumnWidth(3, 100)  # Trạng thái - bé nhất
        # Ẩn tất cả cột từ cột 4 trở đi (nếu có)
        for col in range(4, 100):  # Giới hạn 100 để tránh vòng lặp vô hạn
            self.table.hideColumn(col)
        layout.addWidget(self.table)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(150)
        layout.addWidget(QLabel("Nhật ký"))
        layout.addWidget(self.log_box)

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
        try:
            self.accounts = load_accounts()
            self._refresh_account_list()
            if self.accounts:
                self.account_list.setCurrentRow(0)
                self._on_account_selected(self.account_list.item(0))
        except Exception as exc:
            self._append_log(f"Lỗi khi nạp tài khoản: {exc}")

    def _refresh_account_list(self) -> None:
        self.account_list.clear()
        for account in self.accounts:
            item = QListWidgetItem(account.name)
            item.setData(Qt.UserRole, account)
            self.account_list.addItem(item)

    def _on_account_selected(self, item: QListWidgetItem | None) -> None:
        if not item:
            return
        account: AccountConfig = item.data(Qt.UserRole)
        self.current_account = account
        self._append_log(f"Đã chọn tài khoản: {account.name}")

        tasks = self.account_tasks.get(account.name, [])
        self.table_model.set_tasks(tasks)

        excel_file = self.account_excel_files.get(account.name)
        if excel_file:
            self.file_label.setText(f"File Excel: {excel_file.name}")
        else:
            self.file_label.setText("Chưa chọn file Excel cho tài khoản này")

    def _add_account(self) -> None:
        dialog = AccountDialog(self)
        if dialog.exec() == dialog.DialogCode.Accepted:
            account = dialog.get_account()
            if account:
                from database.database import save_account

                save_account(account)
                self.accounts = load_accounts()
                self._refresh_account_list()
                self.account_list.setCurrentRow(len(self.accounts) - 1)
                self._append_log(f"Đã thêm tài khoản: {account.name}")

    def _edit_account(self) -> None:
        item = self.account_list.currentItem()
        if not item:
            QMessageBox.information(self, "Thông báo", "Hãy chọn tài khoản cần sửa")
            return

        account: AccountConfig = item.data(Qt.UserRole)
        dialog = AccountDialog(self, account)
        if dialog.exec() == dialog.DialogCode.Accepted:
            new_account = dialog.get_account()
            if new_account:
                from database.database import save_account

                old_name = account.name
                if old_name != new_account.name:
                    # Xóa tài khoản cũ và tạo mới với tên mới
                    delete_account(old_name)
                    self.account_tasks[new_account.name] = self.account_tasks.pop(old_name, [])
                    self.account_excel_files[new_account.name] = self.account_excel_files.pop(
                        old_name, None
                    )
                save_account(new_account)
                self.accounts = load_accounts()
                self._refresh_account_list()
                # Tìm lại index của tài khoản đã sửa
                for idx, acc in enumerate(self.accounts):
                    if acc.name == new_account.name:
                        self.account_list.setCurrentRow(idx)
                        break
                self._append_log(f"Đã cập nhật tài khoản: {new_account.name}")

    def _delete_account(self) -> None:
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
            self.accounts = load_accounts()
            self._refresh_account_list()
            if self.accounts:
                self.account_list.setCurrentRow(0)
            else:
                self.current_account = None
                self.table_model.set_tasks([])
                self.file_label.setText("Chưa chọn file Excel")
            self._append_log(f"Đã xóa tài khoản: {account.name}")


    def choose_file(self) -> None:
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
        if not self.current_account:
            return

        try:
            tasks = load_tasks_from_excel(file_path)
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi", str(exc))
            return

        self.account_tasks[self.current_account.name] = tasks
        self.account_excel_files[self.current_account.name] = file_path
        self.file_label.setText(f"File Excel: {file_path.name}")
        self.table_model.set_tasks(tasks)
        self._append_log(f"Đã nạp {len(tasks)} video cho {self.current_account.name}")

    def start_schedule(self) -> None:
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

        self.thread = QThread()
        uploader = YouTubeUploader.from_account(self.current_account)
        self.worker = UploadWorker(uploader)
        self.worker.set_tasks(tasks)
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.process)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.log.connect(self._append_log)
        self.worker.task_started.connect(self._on_task_started)
        self.worker.task_finished.connect(self._on_task_finished)

        self.thread.start()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self._append_log(f"Đã bắt đầu lịch upload cho {self.current_account.name}")

    def stop_schedule(self) -> None:
        if self.worker:
            self.worker.stop()
        self._append_log("Yêu cầu dừng lịch")

    def _on_worker_finished(self) -> None:
        self._append_log("Hoàn tất lịch hoặc đã dừng")
        if self.thread:
            self.thread.quit()
            self.thread.wait(2000)
            self.thread = None
        self.worker = None
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    def _append_log(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"[{timestamp}] {message}")

    def _on_task_started(self, title: str) -> None:
        self.table_model.update_status(title, "Đang upload")
        self._append_log(f"Bắt đầu upload: {title}")

    def _on_task_finished(self, title: str, success: bool, video_id: str) -> None:
        status = "Thành công" if success else "Thất bại"
        self.table_model.update_status(title, status)
        msg = f"Hoàn tất {title}"
        if success and video_id:
            msg += f" | Video ID: {video_id}"
        if not success:
            msg += " (xem log)"
        self._append_log(msg)


def main() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
