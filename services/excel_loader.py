from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List

import pandas as pd

from config import DATE_PARSE_PATTERNS
from models.models import VideoTask
from services.logger import logger

REQUIRED_COLUMNS = {"title", "description", "file_path", "publish_at"}
OPTIONAL_COLUMNS = {"tags"}  # Comma-separated tags


def load_tasks_from_excel(file_path: Path, video_folder: Path | None = None) -> List[VideoTask]:
    """
    Load video tasks from Excel file
    
    Args:
        file_path: Path to Excel file
        video_folder: Optional folder containing video files. 
                      If provided, file_path column in Excel should contain only filenames.
        
    Returns:
        List of VideoTask sorted by publish_at
        
    Raises:
        FileNotFoundError: If Excel file doesn't exist
        ValueError: If required columns are missing
    """
    if not file_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {file_path}")

    logger.info(f"Loading tasks from: {file_path}")
    if video_folder:
        logger.info(f"Video folder: {video_folder}")
    
    df = pd.read_excel(file_path)
    
    # Normalize column names (case-insensitive)
    normalized_columns = {col.lower().strip(): col for col in df.columns}

    missing = REQUIRED_COLUMNS - set(normalized_columns.keys())
    if missing:
        raise ValueError(
            "Thiếu cột bắt buộc trong Excel: " + ", ".join(sorted(missing))
        )

    tasks: List[VideoTask] = []
    skipped = 0
    
    for idx, row in df.iterrows():
        try:
            task = _parse_row(row, normalized_columns, idx, video_folder)
            if task:
                tasks.append(task)
            else:
                skipped += 1
        except Exception as exc:
            logger.warning(f"Skipping row {idx + 2}: {exc}")
            skipped += 1

    if skipped > 0:
        logger.warning(f"Skipped {skipped} invalid rows")
    
    logger.info(f"Loaded {len(tasks)} valid tasks from Excel")
    return sorted(tasks, key=lambda t: t.publish_at)


def _parse_row(row, columns: dict, row_idx: int, video_folder: Path | None = None) -> VideoTask | None:
    """Parse a single row from Excel into VideoTask"""
    raw_title = row.get(columns["title"])
    raw_desc = row.get(columns["description"])
    raw_path = row.get(columns["file_path"])
    raw_publish = row.get(columns["publish_at"])

    # Skip empty rows
    if pd.isna(raw_title) or pd.isna(raw_path) or pd.isna(raw_publish):
        return None

    # Clean title
    title = str(raw_title).strip()
    if not title:
        return None
    
    # Clean description - handle NaN properly
    if pd.isna(raw_desc):
        description = ""
    else:
        description = str(raw_desc).strip()
        # Handle "nan" string
        if description.lower() == "nan":
            description = ""

    # Parse video path
    file_name = str(raw_path).strip()
    if video_folder:
        # Combine folder + filename
        video_path = (video_folder / file_name).resolve()
    else:
        # Use as full path
        video_path = Path(file_name).expanduser().resolve()

    # Parse publish time
    if isinstance(raw_publish, str):
        publish_at = _parse_datetime(raw_publish)
    elif isinstance(raw_publish, (datetime, pd.Timestamp)):
        publish_at = raw_publish.to_pydatetime() if hasattr(raw_publish, 'to_pydatetime') else raw_publish
    else:
        raise ValueError(f"Không hiểu định dạng thời gian: {raw_publish}")

    # Parse tags (optional column)
    tags = []
    if "tags" in columns:
        raw_tags = row.get(columns["tags"])
        if not pd.isna(raw_tags) and str(raw_tags).strip().lower() != "nan":
            # Split by comma and clean each tag
            tags = [tag.strip() for tag in str(raw_tags).split(",") if tag.strip()]

    return VideoTask(
        title=title,
        description=description,
        video_path=video_path,
        publish_at=publish_at,
        tags=tags,
    )


def _parse_datetime(value: str) -> datetime:
    """Parse datetime string using multiple format patterns"""
    value = value.strip()
    
    for pattern in DATE_PARSE_PATTERNS:
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            continue
    
    raise ValueError(f"Không thể parse thời gian: {value}")
