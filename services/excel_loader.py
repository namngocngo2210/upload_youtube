from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List

import pandas as pd

from models.models import VideoTask

REQUIRED_COLUMNS = {"title", "description", "file_path", "publish_at"}


def load_tasks_from_excel(file_path: Path) -> List[VideoTask]:
    if not file_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {file_path}")

    df = pd.read_excel(file_path)
    normalized_columns = {col.lower().strip(): col for col in df.columns}

    missing = REQUIRED_COLUMNS - set(normalized_columns.keys())
    if missing:
        raise ValueError(
            "Thiếu cột bắt buộc trong Excel: " + ", ".join(sorted(missing))
        )

    tasks: List[VideoTask] = []
    for _, row in df.iterrows():
        raw_title = str(row[normalized_columns["title"]]).strip()
        raw_desc = str(row[normalized_columns["description"]]).strip()
        raw_path = Path(str(row[normalized_columns["file_path"]]).strip())
        raw_publish = row[normalized_columns["publish_at"]]

        if pd.isna(raw_title) or pd.isna(raw_path) or pd.isna(raw_publish):
            continue

        if isinstance(raw_publish, str):
            publish_at = _parse_datetime(raw_publish)
        elif isinstance(raw_publish, (datetime, pd.Timestamp)):
            publish_at = raw_publish.to_pydatetime()
        else:
            raise ValueError(f"Không hiểu định dạng thời gian: {raw_publish}")

        tasks.append(
            VideoTask(
                title=raw_title,
                description=raw_desc,
                video_path=raw_path.expanduser().resolve(),
                publish_at=publish_at,
            )
        )

    return sorted(tasks, key=lambda t: t.publish_at)


def _parse_datetime(value: str) -> datetime:
    patterns = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d-%m-%Y %H:%M",
        "%d-%m-%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%Y/%m/%d %H:%M",
    ]
    for pattern in patterns:
        try:
            return datetime.strptime(value, pattern)
        except ValueError:
            continue
    raise ValueError(f"Không thể parse thời gian: {value}")
