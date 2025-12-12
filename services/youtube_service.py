from __future__ import annotations

import time
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

import httplib2
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from google_auth_httplib2 import AuthorizedHttp

from config import (
    YOUTUBE_SCOPES,
    DEFAULT_CATEGORY_ID,
    UPLOAD_CHUNK_SIZE,
    MAX_UPLOAD_RETRIES,
    RETRY_BASE_DELAY,
)
from models.models import AccountConfig, VideoTask
from services.logger import logger


class YouTubeUploader:
    """Thread-safe YouTube uploader with progress callbacks"""
    
    def __init__(
        self,
        client_secret_path: Path | None = None,
        token_path: Path | None = None,
        proxy_url: str | None = None,
        default_category_id: str = DEFAULT_CATEGORY_ID,
    ) -> None:
        self.client_secret_path = client_secret_path or Path("client_secret.json")
        self.token_path = token_path or Path("token.json")
        self.proxy_url = proxy_url
        self.default_category_id = default_category_id
        self.youtube = None
        self._lock = threading.Lock()

    @classmethod
    def from_account(cls, account: AccountConfig) -> "YouTubeUploader":
        """Create uploader from account config"""
        return cls(
            client_secret_path=account.client_secret_path,
            token_path=account.token_path,
            proxy_url=account.proxy,
        )

    def ensure_authorized(self) -> None:
        """Ensure OAuth2 authorization is valid (thread-safe)"""
        with self._lock:
            creds = self._load_credentials()
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    logger.info("Refreshing expired credentials...")
                    creds.refresh(Request())
                else:
                    logger.info("Starting OAuth2 flow for authorization...")
                    flow = InstalledAppFlow.from_client_secrets_file(
                        str(self.client_secret_path), YOUTUBE_SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                self._save_credentials(creds)
            
            http = self._build_http(creds)
            self.youtube = build(
                "youtube",
                "v3",
                credentials=None if http else creds,
                http=http,
                cache_discovery=False,
            )

    def upload(
        self,
        task: VideoTask,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> dict:
        """
        Upload a video to YouTube
        
        Args:
            task: VideoTask containing video details
            progress_callback: Optional callback(progress_percent) for progress updates
        
        Returns:
            YouTube API response dict
        """
        if not self.youtube:
            self.ensure_authorized()

        # Validate video file exists
        if not task.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {task.video_path}")

        body = {
            "snippet": {
                "title": task.title,
                "description": task.description,
                "categoryId": self.default_category_id,
                "tags": task.tags if task.tags else [],
            },
            "status": {
                "privacyStatus": "private",
                "publishAt": _to_rfc3339(task.publish_at),
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            str(task.video_path),
            chunksize=UPLOAD_CHUNK_SIZE,
            resumable=True,
            mimetype="video/*",
        )

        request = self.youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )
        
        return self._resumable_upload(request, progress_callback)

    def _resumable_upload(
        self,
        request,
        progress_callback: Optional[Callable[[int], None]] = None,
    ) -> dict:
        """Handle resumable upload with retries and progress"""
        response = None
        retry = 0
        
        while response is None:
            try:
                status, response = request.next_chunk()
                if status:
                    progress = int(status.progress() * 100)
                    logger.debug(f"Upload progress: {progress}%")
                    if progress_callback:
                        progress_callback(progress)
            except HttpError as err:
                retry += 1
                if retry > MAX_UPLOAD_RETRIES:
                    logger.error(f"Upload failed after {MAX_UPLOAD_RETRIES} retries: {err}")
                    raise
                
                sleep_time = RETRY_BASE_DELAY ** retry
                logger.warning(f"Upload error, retrying in {sleep_time}s (attempt {retry}/{MAX_UPLOAD_RETRIES})")
                time.sleep(sleep_time)
        
        logger.info(f"Upload completed successfully. Video ID: {response.get('id', 'unknown')}")
        return response

    def _load_credentials(self) -> Optional[Credentials]:
        """Load credentials from token file"""
        if self.token_path.exists():
            return Credentials.from_authorized_user_file(str(self.token_path), YOUTUBE_SCOPES)
        return None

    def _save_credentials(self, creds: Credentials) -> None:
        """Save credentials to token file"""
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        self.token_path.write_text(creds.to_json(), encoding="utf-8")
        logger.debug(f"Credentials saved to {self.token_path}")

    def _build_http(self, creds: Credentials):
        """Build HTTP client with optional proxy"""
        if not self.proxy_url:
            return None
            
        parsed = urlparse(self.proxy_url)
        if not parsed.hostname or not parsed.port:
            raise ValueError(f"Invalid proxy URL: {self.proxy_url}")
        
        proxy_info = httplib2.ProxyInfo(
            proxy_type=httplib2.socks.PROXY_TYPE_HTTP,
            proxy_host=parsed.hostname,
            proxy_port=parsed.port,
            proxy_user=parsed.username,
            proxy_pass=parsed.password,
        )
        base_http = httplib2.Http(proxy_info=proxy_info)
        return AuthorizedHttp(creds, http=base_http)


def _to_rfc3339(dt: datetime) -> str:
    """Convert datetime to RFC3339 format for YouTube API"""
    if dt.tzinfo is None:
        local_tz = datetime.now().astimezone().tzinfo or timezone.utc
        dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
