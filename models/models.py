from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class VideoTask:
    title: str
    description: str
    video_path: Path
    publish_at: datetime

    @property
    def is_ready(self) -> bool:
        return self.video_path.exists()


@dataclass
class AccountConfig:
    name: str
    client_secret_path: Path
    token_path: Path
    proxy: str | None = None

    def normalize(self) -> "AccountConfig":
        return AccountConfig(
            name=self.name.strip(),
            client_secret_path=self.client_secret_path.expanduser().resolve(),
            token_path=self.token_path.expanduser().resolve(),
            proxy=(self.proxy.strip() if self.proxy else None),
        )
