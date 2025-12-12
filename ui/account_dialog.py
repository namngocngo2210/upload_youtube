from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from models.models import AccountConfig

CREDENTIALS_DIR = Path("credentials")


class AccountDialog(QDialog):
    def __init__(self, parent: QWidget | None = None, account: AccountConfig | None = None):
        super().__init__(parent)
        self.account = account
        self.setWindowTitle("Sửa tài khoản" if account else "Thêm tài khoản")
        self.setMinimumWidth(500)

        layout = QFormLayout(self)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Tên tài khoản")
        layout.addRow("Tên tài khoản:", self.name_edit)

        self.client_secret_edit = QLineEdit()
        self.client_secret_edit.setPlaceholderText(
            "Chọn file JSON credential từ Google Console"
        )
        self.client_secret_edit.setReadOnly(True)
        btn_client = QPushButton("Upload file...")
        btn_client.clicked.connect(self._choose_client_secret)
        client_row = QHBoxLayout()
        client_row.addWidget(self.client_secret_edit)
        client_row.addWidget(btn_client)
        layout.addRow("Credential JSON:", client_row)

        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("http://user:pass@host:port (để trống nếu không dùng)")
        layout.addRow("Proxy (tùy chọn):", self.proxy_edit)

        if account:
            self.name_edit.setText(account.name)
            self.client_secret_edit.setText(str(account.client_secret_path))
            if account.proxy:
                self.proxy_edit.setText(account.proxy)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _choose_client_secret(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn file credential JSON từ Google Console",
            str(Path.home()),
            "JSON Files (*.json)",
        )
        if path:
            source_path = Path(path)
            if not source_path.exists():
                QMessageBox.warning(self, "Lỗi", "File không tồn tại")
                return

            # Kiểm tra tên tài khoản đã nhập chưa
            account_name = self.name_edit.text().strip()
            if not account_name:
                QMessageBox.information(
                    self,
                    "Thông báo",
                    "Vui lòng nhập tên tài khoản trước khi upload file credential",
                )
                return

            # Tạo thư mục credentials nếu chưa có
            CREDENTIALS_DIR.mkdir(exist_ok=True)
            account_dir = CREDENTIALS_DIR / account_name
            account_dir.mkdir(exist_ok=True)

            # Copy file vào thư mục credentials
            dest_path = account_dir / "client_secret.json"
            try:
                shutil.copy2(source_path, dest_path)
                self.client_secret_edit.setText(str(dest_path))
                QMessageBox.information(
                    self,
                    "Thành công",
                    f"Đã lưu file credential vào:\n{dest_path}",
                )
            except Exception as exc:
                QMessageBox.critical(self, "Lỗi", f"Không thể copy file: {exc}")
                return

    def get_account(self) -> AccountConfig | None:
        name = self.name_edit.text().strip()
        client_secret = self.client_secret_edit.text().strip()
        proxy = self.proxy_edit.text().strip() or None

        if not name:
            QMessageBox.warning(self, "Lỗi", "Tên tài khoản không được để trống")
            return None
        if not client_secret:
            QMessageBox.warning(self, "Lỗi", "Credential JSON không được để trống")
            return None

        # Tự động tạo đường dẫn token dựa trên tên tài khoản
        token = str(CREDENTIALS_DIR / name / "token.json")

        try:
            client_secret_path = Path(client_secret)
            token_path = Path(token)

            # Đảm bảo thư mục token tồn tại
            token_path.parent.mkdir(parents=True, exist_ok=True)

            if not client_secret_path.exists():
                QMessageBox.warning(
                    self, "Lỗi", f"File client_secret không tồn tại:\n{client_secret_path}"
                )
                return None

            return AccountConfig(
                name=name,
                client_secret_path=client_secret_path,
                token_path=token_path,
                proxy=proxy,
            ).normalize()
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi", f"Không thể tạo tài khoản: {exc}")
            return None

