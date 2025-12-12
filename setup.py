"""
Setup script để build ứng dụng Upload YouTube thành file executable
Sử dụng: 
    python setup.py build --platform=macos
    python setup.py build --platform=windows
    python setup.py build --platform=linux
    python setup.py build (tự động phát hiện platform)
"""

import os
import shutil
import sys
import warnings
from pathlib import Path

from cx_Freeze import Executable, setup
from cx_Freeze.hooks import get_qt_plugins_paths

# Tắt warning về file không tồn tại khi build
warnings.filterwarnings("ignore", category=UserWarning)

# Monkey patch shutil.copy2 để bỏ qua file không tồn tại
_original_copy2 = shutil.copy2


def _safe_copy2(src, dst, *args, **kwargs):
    """Wrapper cho shutil.copy2 để bỏ qua file không tồn tại"""
    try:
        if not os.path.exists(src):
            return None
        return _original_copy2(src, dst, *args, **kwargs)
    except (FileNotFoundError, OSError) as e:
        # Bỏ qua các lỗi file không tồn tại
        excluded_paths = [
            "/usr/local/opt/libiodbc",
            "/opt/homebrew/opt/libiodbc",
            "/Applications/Postgres.app",
            "/usr/local/opt/postgresql",
            "/opt/homebrew/opt/postgresql",
        ]
        if any(excluded_path in str(src) for excluded_path in excluded_paths):
            return None
        raise


# Chỉ monkey patch trên macOS
if sys.platform == "darwin":
    shutil.copy2 = _safe_copy2

# Parse arguments từ sys.argv
target_platform = "auto"
build_dir = "build"

if "--platform" in sys.argv:
    idx = sys.argv.index("--platform")
    if idx + 1 < len(sys.argv):
        target_platform = sys.argv[idx + 1]
        sys.argv.remove("--platform")
        sys.argv.remove(target_platform)

if "--build-dir" in sys.argv:
    idx = sys.argv.index("--build-dir")
    if idx + 1 < len(sys.argv):
        build_dir = sys.argv[idx + 1]
        sys.argv.remove("--build-dir")
        sys.argv.remove(build_dir)
elif "--target-dir" in sys.argv:
    idx = sys.argv.index("--target-dir")
    if idx + 1 < len(sys.argv):
        build_dir = sys.argv[idx + 1]
        sys.argv.remove("--target-dir")
        sys.argv.remove(build_dir)

# Xác định platform
if target_platform == "auto":
    if sys.platform == "win32":
        target_platform = "windows"
    elif sys.platform == "darwin":
        target_platform = "macos"
    else:
        target_platform = "linux"

print(f"Building for platform: {target_platform}")
if build_dir:
    print(f"Build directory: {build_dir}")

# Thư mục gốc của project
base_dir = Path(__file__).parent

# Tùy chọn build chung
base_build_options = {
    "packages": [
        "PySide6",
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "pandas",
        "numpy",  # pandas phụ thuộc vào numpy
        "openpyxl",
        "google",
        "googleapiclient",
        "google_auth_oauthlib",
        "google_auth_httplib2",
        "httplib2",
        "sqlite3",
    ],
    "includes": [
        "ui.app",
        "ui.account_dialog",
        "services.youtube_service",
        "services.scheduler",
        "services.excel_loader",
        "services.account_manager",
        "database.database",
        "models.models",
    ],
    "include_files": [],
    "excludes": [
        "tkinter",
        "matplotlib",
        "scipy",
        "pydoc",
        "unittest",
        "email",
        "http",
        "xml",
        "pydoc_data",
        "test",
        "tests",
    ],
    "optimize": 2,
    "zip_include_packages": ["encodings", "importlib"],
}

# Tùy chỉnh theo platform
if target_platform == "windows":
    build_exe_options = {
        **base_build_options,
        "include_msvcrt": True,
    }
    executable_base = "Win32GUI"  # Ẩn console
    executable_name = "UploadYouTube.exe"
    icon_path = None  # Có thể thêm icon.ico
elif target_platform == "macos":
    # Danh sách các file/đường dẫn cần loại bỏ
    exclude_patterns = [
        # ODBC
        "libiodbc",
        "/usr/local/opt/libiodbc",
        "/opt/homebrew/opt/libiodbc",
        # PostgreSQL
        "libpq",
        "/Applications/Postgres.app",
        "/usr/local/opt/postgresql",
        "/opt/homebrew/opt/postgresql",
        # SSL/Crypto (nếu không cần)
        # "libcrypto",
        # "libssl",
    ]

    build_exe_options = {
        **base_build_options,
        "bin_excludes": [
            # ODBC libraries (không cần thiết cho PySide6)
            "libiodbc.2.dylib",
            "libiodbcinst.2.dylib",
            # PostgreSQL libraries (không cần thiết)
            "libpq.5.dylib",
            "libpq.dylib",
        ],
        # Sử dụng bin_path_excludes để loại bỏ toàn bộ thư mục
        "bin_path_excludes": [
            "/usr/local/opt/libiodbc",
            "/opt/homebrew/opt/libiodbc",
            "/Applications/Postgres.app",
            "/usr/local/opt/postgresql",
            "/opt/homebrew/opt/postgresql",
        ],
    }
    executable_base = None
    executable_name = "upload_youtube"
    icon_path = None  # Có thể thêm icon.icns
else:  # linux
    build_exe_options = base_build_options
    executable_base = None
    executable_name = "upload_youtube"
    icon_path = None

# Executable
executables = [
    Executable(
        script="main.py",
        base=executable_base,
        target_name=executable_name,
        icon=icon_path,
    )
]

# Cấu hình build_exe
if build_dir:
    # Nếu chỉ định build_dir, thêm vào options
    build_exe_config = {
        **build_exe_options,
        "build_exe": build_dir,
    }
else:
    build_exe_config = build_exe_options

setup(
    name="Upload YouTube",
    version="1.0.0",
    description="Ứng dụng upload video lên YouTube theo lịch",
    options={"build_exe": build_exe_config},
    executables=executables,
)

