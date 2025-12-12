"""
Centralized configuration for YouTube Upload application
"""
from pathlib import Path

# ============ PATHS ============
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
CREDENTIALS_DIR = BASE_DIR / "credentials"
LOG_DIR = DATA_DIR / "logs"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
CREDENTIALS_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# Database
DB_PATH = DATA_DIR / "youtube.db"

# ============ YOUTUBE API ============
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
DEFAULT_CATEGORY_ID = "22"  # People & Blogs
UPLOAD_CHUNK_SIZE = -1  # -1 = single request, or set bytes for chunked
MAX_UPLOAD_RETRIES = 5
RETRY_BASE_DELAY = 2  # seconds, exponential backoff

# ============ SCHEDULER ============
SCHEDULE_CHECK_INTERVAL = 30  # seconds between schedule checks
PARALLEL_UPLOAD_DELAY = 0.5  # seconds between starting parallel uploads

# ============ UI ============
WINDOW_WIDTH = 1200
WINDOW_HEIGHT = 700
SIDEBAR_WIDTH = 250

# Table column widths
COL_WIDTH_TITLE = 250
COL_WIDTH_DESCRIPTION = 300
COL_WIDTH_PUBLISH_TIME = 150
COL_WIDTH_STATUS = 100

# Log box settings
LOG_MAX_LINES = 500  # Prevent memory leak

# ============ DATE FORMATS ============
DATE_DISPLAY_FORMAT = "%d-%m-%Y %H:%M"
DATE_PARSE_PATTERNS = [
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%Y/%m/%d %H:%M",
]
