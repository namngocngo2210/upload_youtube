from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from google_auth_httplib2 import AuthorizedHttp
import httplib2

from models.models import AccountConfig, VideoTask

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


class YouTubeUploader:
    def __init__(
        self,
        client_secret_path: Path | None = None,
        token_path: Path | None = None,
        proxy_url: str | None = None,
        default_category_id: str = "22",
    ) -> None:
        self.client_secret_path = client_secret_path or Path("client_secret.json")
        self.token_path = token_path or Path("token.json")
        self.proxy_url = proxy_url
        self.default_category_id = default_category_id
        self.youtube = None

    @classmethod
    def from_account(cls, account: AccountConfig) -> "YouTubeUploader":
        return cls(
            client_secret_path=account.client_secret_path,
            token_path=account.token_path,
            proxy_url=account.proxy,
        )

    def ensure_authorized(self) -> None:
        creds = self._load_credentials()
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secret_path), SCOPES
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

    def upload(self, task: VideoTask) -> dict:
        if not self.youtube:
            self.ensure_authorized()

        body = {
            "snippet": {
                "title": task.title,
                "description": task.description,
                "categoryId": self.default_category_id,
            },
            "status": {
                "privacyStatus": "private",
                "publishAt": _to_rfc3339(task.publish_at),
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(
            str(task.video_path), chunksize=-1, resumable=True, mimetype="video/*"
        )

        request = self.youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )
        return self._resumable_upload(request)

    def _resumable_upload(self, request):
        response = None
        error = None
        retry = 0
        while response is None:
            try:
                status, response = request.next_chunk()
                if status:
                    progress = int(status.progress() * 100)
                    print(f"Đang upload... {progress}%")
            except HttpError as err:
                error = err
                retry += 1
                if retry > 5:
                    raise
            if error and retry > 0:
                import time

                sleep = 2 ** retry
                print(f"Lỗi upload, thử lại sau {sleep}s")
                time.sleep(sleep)
        return response

    def _load_credentials(self) -> Optional[Credentials]:
        if self.token_path.exists():
            return Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        return None

    def _save_credentials(self, creds: Credentials) -> None:
        self.token_path.write_text(creds.to_json(), encoding="utf-8")

    def _build_http(self, creds: Credentials):
        if not self.proxy_url:
            return None
        parsed = urlparse(self.proxy_url)
        if not parsed.hostname or not parsed.port:
            raise ValueError(f"Proxy không hợp lệ: {self.proxy_url}")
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
    if dt.tzinfo is None:
        local_tz = datetime.now().astimezone().tzinfo or timezone.utc
        dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
