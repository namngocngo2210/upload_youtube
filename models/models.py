from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional


@dataclass
class VideoTask:
    """Represents a video upload task"""
    title: str
    description: str
    video_path: Path
    publish_at: datetime
    tags: List[str] = None  # Optional tags for YouTube video
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = []

    @property
    def is_ready(self) -> bool:
        """Check if video file exists and is ready for upload"""
        return self.video_path.exists() and self.video_path.is_file()
    
    @property
    def file_size_mb(self) -> float:
        """Get video file size in MB (0 if not exists)"""
        if not self.is_ready:
            return 0.0
        return self.video_path.stat().st_size / (1024 * 1024)

    def validate(self) -> list[str]:
        """
        Validate the task and return list of error messages
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        if not self.title or not self.title.strip():
            errors.append("Title is required")
        
        if not self.video_path:
            errors.append("Video path is required")
        elif not self.video_path.exists():
            errors.append(f"Video file not found: {self.video_path}")
        elif not self.video_path.is_file():
            errors.append(f"Video path is not a file: {self.video_path}")
        
        if not self.publish_at:
            errors.append("Publish time is required")
        
        return errors


@dataclass
class AccountConfig:
    """YouTube account configuration"""
    name: str
    client_secret_path: Path
    token_path: Path
    proxy: Optional[str] = None

    def normalize(self) -> "AccountConfig":
        """Normalize paths and strip whitespace"""
        return AccountConfig(
            name=self.name.strip(),
            client_secret_path=self.client_secret_path.expanduser().resolve(),
            token_path=self.token_path.expanduser().resolve(),
            proxy=self.proxy.strip() if self.proxy else None,
        )
    
    def validate(self) -> list[str]:
        """
        Validate the account config and return list of error messages
        
        Returns:
            List of validation error messages (empty if valid)
        """
        errors = []
        
        if not self.name or not self.name.strip():
            errors.append("Account name is required")
        
        if not self.client_secret_path:
            errors.append("Client secret path is required")
        elif not self.client_secret_path.exists():
            errors.append(f"Client secret file not found: {self.client_secret_path}")
        
        if self.proxy:
            # Basic proxy URL validation
            proxy = self.proxy.strip()
            if proxy and not (proxy.startswith("http://") or proxy.startswith("https://")):
                errors.append("Proxy must start with http:// or https://")
        
        return errors

    @property
    def is_authorized(self) -> bool:
        """Check if account has a token file (authorized)"""
        return self.token_path.exists()
