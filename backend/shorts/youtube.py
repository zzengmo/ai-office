"""Link a local desktop account with python -m backend.shorts.youtube."""
import os
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly"]
CONFIG = Path(os.getenv("LOCALAPPDATA", Path.home())) / "AI Office"
TOKEN = CONFIG / "youtube-token.json"


def connect():
    from google_auth_oauthlib.flow import InstalledAppFlow
    CONFIG.mkdir(parents=True, exist_ok=True)
    client = CONFIG / "youtube-client.json"
    if not client.is_file():
        raise SystemExit(f"데스크톱 OAuth 클라이언트 JSON을 다음 경로에 저장하세요.\n{client}")
    flow = InstalledAppFlow.from_client_secrets_file(str(client), SCOPES)
    credentials = flow.run_local_server(host="127.0.0.1", port=0, prompt="consent", timeout_seconds=180)
    pending = TOKEN.with_suffix(".tmp")
    pending.write_text(credentials.to_json(), encoding="utf8")
    pending.replace(TOKEN)


def service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    credentials = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def upload(api, path, title):
    from googleapiclient.http import MediaFileUpload
    media = MediaFileUpload(str(path), mimetype="video/mp4", resumable=True)
    body = {"snippet": {"title": title, "description": "#Shorts"},
            "status": {"privacyStatus": "private"}}
    try:
        return api.videos().insert(part="snippet,status", body=body,
                                   notifySubscribers=False, media_body=media).execute()["id"]
    finally:
        media.stream().close()


def metrics(api, video_id):
    rows = api.videos().list(part="statistics", id=video_id).execute()["items"]
    counts = rows[0]["statistics"]
    return {field: int(counts[field]) if field in counts else None
            for field in ("viewCount", "likeCount", "commentCount")}


if __name__ == "__main__":
    connect()
