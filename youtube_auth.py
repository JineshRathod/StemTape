"""Helpers for resolving YouTube authentication (per-user or server cookies)."""
from pathlib import Path
from typing import Optional


def cookies_look_valid(content: str) -> bool:
    if not content or not content.strip():
        return False
    return "youtube.com" in content.lower()


def resolve_cookies_path(base_dir: Path, user_cookies: Optional[str], job_id: Optional[str] = None) -> Optional[str]:
    """
    Return a cookies.txt path for yt-dlp.
    Priority: per-user cookies (written to temp) > server cookies.txt
    """
    if user_cookies and cookies_look_valid(user_cookies):
        temp_dir = base_dir / "temp"
        temp_dir.mkdir(exist_ok=True)
        name = f"cookies_{job_id}.txt" if job_id else "active_cookies.txt"
        path = temp_dir / name
        path.write_text(user_cookies, encoding="utf-8")
        return str(path)

    server = base_dir / "cookies.txt"
    if server.exists() and server.stat().st_size > 0:
        return str(server)
    return None


def has_youtube_auth(base_dir: Path, user_cookies: Optional[str]) -> bool:
    return resolve_cookies_path(base_dir, user_cookies) is not None
