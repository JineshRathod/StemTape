"""YouTube audio download fallbacks — no user cookies required."""
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import requests

_CACHE = {"invidious": [], "piped": [], "ts": 0.0}
_CACHE_TTL = 300

FALLBACK_INVIDIOUS = [
    "https://inv.nadeko.net",
    "https://yt.chocolatemoo53.com",
    "https://inv.thepixora.com",
    "https://invidious.f5.si",
    "https://invidious.protokolla.fi",
    "https://vid.puffyan.us",
    "https://yewtu.be",
]

FALLBACK_PIPED = [
    "https://pipedapi.kavin.rocks",
    "https://api.piped.private.coffee",
    "https://pipedapi.leptons.xyz",
    "https://piped-api.privacy.com.de",
]


def _fetch_live_instances() -> Tuple[List[str], List[str]]:
    now = time.time()
    if now - _CACHE["ts"] < _CACHE_TTL and (_CACHE["invidious"] or _CACHE["piped"]):
        return _CACHE["invidious"], _CACHE["piped"]

    inv, piped = [], []
    try:
        r = requests.get("https://api.invidious.io/instances.json?sort_by=health", timeout=12)
        for _name, info in r.json():
            if info.get("type") != "https":
                continue
            mon = info.get("monitor") or {}
            if mon.get("down") is True:
                continue
            uri = info.get("uri")
            if uri:
                inv.append(uri)
    except Exception as e:
        print(f"Instance list (invidious) failed: {e}")

    try:
        r = requests.get("https://piped-instances.kavin.rocks/", timeout=12)
        for item in r.json():
            api = item.get("api_url")
            if api:
                piped.append(api.rstrip("/"))
    except Exception as e:
        print(f"Instance list (piped) failed: {e}")

    inv = inv or FALLBACK_INVIDIOUS
    piped = piped or FALLBACK_PIPED
    _CACHE.update({"invidious": inv, "piped": piped, "ts": now})
    return inv, piped


def extract_video_id(url: str) -> Optional[str]:
    if not url:
        return None
    url = url.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    parsed = urlparse(url)
    if parsed.hostname and "youtu" in parsed.hostname:
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [None])[0]
        m = re.match(r"^/(?:embed|v|shorts)/([^/?]+)", parsed.path or "")
        if m:
            return m.group(1)
    return None


def _is_audio(f: dict) -> bool:
    mime = (f.get("mimeType") or f.get("type") or "").lower()
    return "audio" in mime and bool(f.get("url"))


def _pick_audio_url(formats: list) -> Optional[str]:
    audio = [f for f in formats if _is_audio(f)]
    if not audio:
        return None
    audio.sort(key=lambda f: f.get("bitrate", f.get("quality", 0)), reverse=True)
    return audio[0]["url"]


def fetch_via_invidious(video_id: str) -> Tuple[Optional[str], str, str]:
    instances, _ = _fetch_live_instances()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; STEMTAPE/1.0)"}
    for base in instances:
        try:
            r = requests.get(f"{base}/api/v1/videos/{video_id}", timeout=15, headers=headers)
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                continue
            data = r.json()
            formats = list(data.get("adaptiveFormats") or [])
            formats.extend(data.get("formatStreams") or [])
            stream = _pick_audio_url(formats)
            if not stream:
                continue
            title = data.get("title") or "unknown_track"
            author = data.get("author") or ""
            print(f"✅ Invidious stream via {base}")
            return stream, title, author
        except Exception as e:
            print(f"Invidious {base}: {e}")
    return None, "unknown_track", ""


def fetch_via_piped(video_id: str) -> Tuple[Optional[str], str, str]:
    _, instances = _fetch_live_instances()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; STEMTAPE/1.0)"}
    for base in instances:
        try:
            r = requests.get(f"{base}/streams/{video_id}", timeout=15, headers=headers)
            if r.status_code != 200:
                continue
            data = r.json()
            stream = _pick_audio_url(data.get("audioStreams") or [])
            if not stream:
                continue
            title = data.get("title") or "unknown_track"
            author = data.get("uploader") or ""
            print(f"✅ Piped stream via {base}")
            return stream, title, author
        except Exception as e:
            print(f"Piped {base}: {e}")
    return None, "unknown_track", ""


# ── Cobalt API fallback ──────────────────────────────────────────────────────

COBALT_INSTANCES = [
    "https://api.cobalt.tools",
    "https://cobalt-api.kwiatekmiki.com",
    "https://cobalt.api.timelessnesses.me",
]


def fetch_via_cobalt(video_id: str) -> Tuple[Optional[str], str, str]:
    """Try Cobalt API instances to get an audio stream URL."""
    yt_url = f"https://www.youtube.com/watch?v={video_id}"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    }
    payload = json.dumps({
        "url": yt_url,
        "downloadMode": "audio",
        "audioFormat": "mp3",
    }).encode("utf-8")

    for base in COBALT_INSTANCES:
        try:
            api_url = f"{base.rstrip('/')}/"
            req = urllib.request.Request(api_url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            status = data.get("status")
            if status in ("tunnel", "redirect", "stream"):
                stream = data.get("url")
                if stream:
                    title = data.get("filename", "unknown_track")
                    # Strip extension from filename for display
                    title = re.sub(r'\.[a-zA-Z0-9]{2,4}$', '', title)
                    print(f"✅ Cobalt stream via {base}")
                    return stream, title, ""
            elif status == "error":
                print(f"Cobalt {base}: error - {data.get('error', {}).get('code', 'unknown')}")
        except Exception as e:
            print(f"Cobalt {base}: {e}")
    return None, "unknown_track", ""


def fetch_stream(video_id: str) -> Tuple[Optional[str], str, str]:
    url, title, artist = fetch_via_invidious(video_id)
    if url:
        return url, title, artist
    url, title, artist = fetch_via_piped(video_id)
    if url:
        return url, title, artist
    return fetch_via_cobalt(video_id)


def download_stream_to_mp3(stream_url: str, output_path: Path) -> Path:
    output_path = output_path.with_suffix(".mp3")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    headers = (
        "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36\r\n"
        "Referer: https://www.youtube.com/\r\n"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-headers", headers,
        "-i", stream_url,
        "-vn", "-acodec", "libmp3lame", "-b:a", "192k",
        str(output_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {(result.stderr or result.stdout)[-400:]}")
    return output_path


def safe_title(name: str) -> str:
    return "".join(c for c in name if c.isalnum() or c in (" ", "-", "_")).rstrip() or "unknown_track"


def is_bot_block_error(err: str) -> bool:
    err_l = (err or "").lower()
    return any(x in err_l for x in ("sign in to confirm", "not a bot", "confirm you're", "cookies"))


def get_track_info(video_id: str) -> dict:
    stream, title, artist = fetch_stream(video_id)
    if not stream:
        return {"title": "Unknown", "raw_title": "Unknown", "artist": "", "ok": False}
    full = f"{artist} - {title}" if artist and artist.lower() not in title.lower() else title
    return {
        "title": full,
        "raw_title": title,
        "artist": artist,
        "ok": True,
        "is_playlist": False,
        "entries": [],
    }
