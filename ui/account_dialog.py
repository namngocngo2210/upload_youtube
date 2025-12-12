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

from config import CREDENTIALS_DIR
from models.models import AccountConfig


class AccountDialog(QDialog):
    """Dialog for adding/editing YouTube account configuration"""
    
    def __init__(self, parent: QWidget | None = None, account: AccountConfig | None = None):
        super().__init__(parent)
        self.account = account
        self.setWindowTitle("Sửa tài khoản" if account else "Thêm tài khoản")
        self.setMinimumWidth(500)

        layout = QFormLayout(self)

        # Account name
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Tên tài khoản")
        layout.addRow("Tên tài khoản:", self.name_edit)

        # Client secret file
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

        # Proxy (optional)
        self.proxy_edit = QLineEdit()
        self.proxy_edit.setPlaceholderText("http://user:pass@host:port (để trống nếu không dùng)")
        layout.addRow("Proxy (tùy chọn):", self.proxy_edit)

        # Pre-fill if editing existing account
        if account:
            self.name_edit.setText(account.name)
            self.client_secret_edit.setText(str(account.client_secret_path))
            if account.proxy:
                self.proxy_edit.setText(account.proxy)

        # Dialog buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _choose_client_secret(self) -> None:
        """Handle client secret file selection"""
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn file credential JSON từ Google Console",
            str(Path.home()),
            "JSON Files (*.json)",
        )
        if not path:
            return
            
        source_path = Path(path)
        if not source_path.exists():
            QMessageBox.warning(self, "Lỗi", "File không tồn tại")
            return

        # Require account name first
        account_name = self.name_edit.text().strip()
        if not account_name:
            QMessageBox.information(
                self,
                "Thông báo",
                "Vui lòng nhập tên tài khoản trước khi upload file credential",
            )
            return

        # Create account directory in credentials folder
        CREDENTIALS_DIR.mkdir(exist_ok=True)
        account_dir = CREDENTIALS_DIR / account_name
        account_dir.mkdir(exist_ok=True)

        # Copy file to credentials directory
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

    def get_account(self) -> AccountConfig | None:
        """
        Validate and return AccountConfig from dialog inputs
        
        Returns:
            AccountConfig if valid, None otherwise
        """
        name = self.name_edit.text().strip()
        client_secret = self.client_secret_edit.text().strip()
        proxy = self.proxy_edit.text().strip() or None

        # Validate name
        if not name:
            QMessageBox.warning(self, "Lỗi", "Tên tài khoản không được để trống")
            return None
        
        # Validate client secret
        if not client_secret:
            QMessageBox.warning(self, "Lỗi", "Credential JSON không được để trống")
            return None

        # Auto-generate token path based on account name
        token_path = CREDENTIALS_DIR / name / "token.json"

        try:
            client_secret_path = Path(client_secret)

            # Ensure token directory exists
            token_path.parent.mkdir(parents=True, exist_ok=True)

            if not client_secret_path.exists():
                QMessageBox.warning(
                    self, "Lỗi", f"File client_secret không tồn tại:\n{client_secret_path}"
                )
                return None

            account = AccountConfig(
                name=name,
                client_secret_path=client_secret_path,
                token_path=token_path,
                proxy=proxy,
            ).normalize()
            
            # Validate account
            errors = account.validate()
            if errors:
                QMessageBox.warning(self, "Lỗi", "\n".join(errors))
                return None
            
            return account
            
        except Exception as exc:
            QMessageBox.critical(self, "Lỗi", f"Không thể tạo tài khoản: {exc}")
            return None
