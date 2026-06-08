"""YouTube audio download fallbacks — no user cookies required."""
import json
import re
import subprocess
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import requests
import os

_CACHE = {"invidious": [], "piped": [], "ts": 0.0}

def _get_proxies() -> Optional[dict]:
    proxy = os.environ.get("YOUTUBE_PROXY")
    if proxy:
        return {"http": proxy, "https": proxy}
    return None

def _get_urllib_opener():
    proxy = os.environ.get("YOUTUBE_PROXY")
    if proxy:
        handler = urllib.request.ProxyHandler({'http': proxy, 'https': proxy})
        return urllib.request.build_opener(handler)
    return urllib.request.build_opener()

_CACHE_TTL = 300

# Ordered by reliability — working instances first
FALLBACK_INVIDIOUS = [
    "https://inv.thepixora.com",
    "https://invidious.nerdvpn.de",
    "https://inv.nadeko.net",
    "https://yt.chocolatemoo53.com",
    "https://invidious.f5.si",
    "https://invidious.protokolla.fi",
    "https://vid.puffyan.us",
    "https://yewtu.be",
]

FALLBACK_PIPED = [
    "https://pipedapi.kavin.rocks",
    "https://api.piped.private.coffee",
    "https://pipedapi.leptons.xyz",
]


def _fetch_live_instances() -> Tuple[List[str], List[str]]:
    now = time.time()
    if now - _CACHE["ts"] < _CACHE_TTL and (_CACHE["invidious"] or _CACHE["piped"]):
        return _CACHE["invidious"], _CACHE["piped"]

    inv, piped = [], []
    proxies = _get_proxies()
    try:
        r = requests.get("https://api.invidious.io/instances.json?sort_by=health", timeout=12, proxies=proxies)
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
        r = requests.get("https://piped-instances.kavin.rocks/", timeout=12, proxies=proxies)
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
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
    proxies = _get_proxies()
    for base in instances:
        try:
            r = requests.get(f"{base}/api/v1/videos/{video_id}", timeout=15, headers=headers, proxies=proxies)
            if r.status_code != 200:
                print(f"Invidious {base}: HTTP {r.status_code}")
                continue
            ct = r.headers.get("content-type", "")
            if "json" not in ct:
                print(f"Invidious {base}: not JSON ({ct})")
                continue
            data = r.json()
            formats = list(data.get("adaptiveFormats") or [])
            formats.extend(data.get("formatStreams") or [])
            stream = _pick_audio_url(formats)
            if not stream:
                print(f"Invidious {base}: no audio stream found")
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
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
    proxies = _get_proxies()
    for base in instances:
        try:
            r = requests.get(f"{base}/streams/{video_id}", timeout=15, headers=headers, proxies=proxies)
            if r.status_code != 200:
                print(f"Piped {base}: HTTP {r.status_code}")
                continue
            data = r.json()
            stream = _pick_audio_url(data.get("audioStreams") or [])
            if not stream:
                print(f"Piped {base}: no audio stream found")
                continue
            title = data.get("title") or "unknown_track"
            author = data.get("uploader") or ""
            print(f"✅ Piped stream via {base}")
            return stream, title, author
        except Exception as e:
            print(f"Piped {base}: {e}")
    return None, "unknown_track", ""


# ── YouTube Innertube API (direct, no proxy needed) ──────────────────────────

_INNERTUBE_API_URL = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"
_INNERTUBE_CLIENTS = [
    {
        "name": "android",
        "context": {
            "client": {
                "clientName": "ANDROID",
                "clientVersion": "20.10.38",
                "androidSdkVersion": 34,
                "hl": "en",
                "gl": "US",
                "osName": "Android",
                "osVersion": "14",
            }
        },
        "user_agent": "com.google.android.youtube/20.10.38 (Linux; U; Android 14; en_US) gzip",
        "client_id": "3",
    },
    {
        "name": "ios",
        "context": {
            "client": {
                "clientName": "IOS",
                "clientVersion": "20.10.4",
                "deviceMake": "Apple",
                "deviceModel": "iPhone16,2",
                "hl": "en",
                "gl": "US",
                "osName": "iPhone",
                "osVersion": "17.5.1.21F90",
            }
        },
        "user_agent": "com.google.ios.youtube/20.10.4 (iPhone16,2; U; CPU iOS 17_5_1 like Mac OS X;)",
        "client_id": "5",
    },
]


def fetch_via_innertube(video_id: str) -> Tuple[Optional[str], str, str]:
    """Try YouTube's internal Innertube API directly with mobile client spoofing."""
    for client in _INNERTUBE_CLIENTS:
        try:
            payload = json.dumps({
                "videoId": video_id,
                "context": client["context"],
                "contentCheckOk": True,
                "racyCheckOk": True,
            }).encode("utf-8")

            headers = {
                "Content-Type": "application/json",
                "User-Agent": client["user_agent"],
                "X-YouTube-Client-Name": client["client_id"],
                "X-YouTube-Client-Version": client["context"]["client"]["clientVersion"],
            }

            req = urllib.request.Request(_INNERTUBE_API_URL, data=payload, headers=headers, method="POST")
            opener = _get_urllib_opener()
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            # Check for playability errors
            ps = data.get("playabilityStatus", {})
            if ps.get("status") != "OK":
                reason = ps.get("reason", ps.get("status", "unknown"))
                print(f"Innertube ({client['name']}): not playable - {reason}")
                continue

            # Extract audio streams
            streaming = data.get("streamingData", {})
            formats = list(streaming.get("adaptiveFormats") or [])
            formats.extend(streaming.get("formats") or [])

            audio_formats = [f for f in formats if "audio" in (f.get("mimeType") or "").lower() and f.get("url")]
            if not audio_formats:
                print(f"Innertube ({client['name']}): no audio URLs in response")
                continue

            # Pick highest quality audio
            audio_formats.sort(key=lambda f: f.get("bitrate", 0), reverse=True)
            stream_url = audio_formats[0]["url"]

            # Get title from video details
            vd = data.get("videoDetails", {})
            title = vd.get("title", "unknown_track")
            author = vd.get("author", "")

            print(f"✅ Innertube ({client['name']}) stream for: {title[:50]}")
            return stream_url, title, author

        except urllib.error.HTTPError as e:
            print(f"Innertube ({client['name']}): HTTP {e.code}")
        except Exception as e:
            print(f"Innertube ({client['name']}): {str(e)[:120]}")

    return None, "unknown_track", ""


def fetch_via_soundcloud(video_id: str) -> Tuple[Optional[str], str, str]:
    """Fallback: Get YouTube metadata via oEmbed, then search and download from SoundCloud."""
    print("Trying SoundCloud fallback...")
    try:
        # 1. Get YouTube metadata safely via noembed (third party oEmbed proxy)
        oembed_urls = [
            f"https://noembed.com/embed?url=https://www.youtube.com/watch?v={video_id}",
            f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={video_id}&format=json"
        ]
        
        data = {}
        for oembed_url in oembed_urls:
            try:
                opener = _get_urllib_opener()
                req = urllib.request.Request(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
                with opener.open(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("title"):
                        break
            except Exception as e:
                print(f"oEmbed fetch failed for {oembed_url}: {e}")
                
        yt_title = data.get("title", "")
        yt_author = data.get("author_name", "")
        if not yt_title:
            print("SoundCloud fallback failed: Could not get title from any oEmbed provider")
            return None, "unknown_track", ""

        # Clean author string for better search results
        clean_author = yt_author.replace(" - Topic", "").replace("VEVO", "")
        search_query = f"{yt_title} {clean_author}".strip()
        print(f"SoundCloud searching for: '{search_query}'")

        # 2. Search SoundCloud via yt-dlp
        cmd = [
            "yt-dlp",
            "--dump-single-json",
            "--no-warnings",
            "--quiet",
            f"scsearch1:{search_query}"
        ]
        
        # Pass proxy to yt-dlp if configured
        proxy = os.environ.get("YOUTUBE_PROXY")
        if proxy:
            cmd.extend(["--proxy", proxy])

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if result.returncode != 0:
            print(f"SoundCloud yt-dlp error: {result.stderr.strip()}")
            return None, "unknown_track", ""

        info = json.loads(result.stdout)
        entries = info.get("entries", [info])
        if not entries:
            print("SoundCloud search returned no results.")
            return None, "unknown_track", ""

        sc_track = entries[0]
        stream_url = sc_track.get("url")
        if not stream_url:
            print("SoundCloud track has no direct stream URL in dump.")
            return None, "unknown_track", ""

        title = sc_track.get("title", yt_title)
        artist = sc_track.get("uploader", clean_author)
        
        print(f"✅ SoundCloud fallback success: {title}")
        return stream_url, title, artist

    except Exception as e:
        print(f"SoundCloud fallback exception: {e}")
        import traceback
        traceback.print_exc()
        return None, "unknown_track", ""


def fetch_stream(video_id: str) -> Tuple[Optional[str], str, str]:
    # 1. Try Innertube (direct YouTube API, most likely to work)
    url, title, artist = fetch_via_innertube(video_id)
    if url:
        return url, title, artist

    # 2. Invidious mirrors
    url, title, artist = fetch_via_invidious(video_id)
    if url:
        return url, title, artist

    # 3. Piped mirrors
    url, title, artist = fetch_via_piped(video_id)
    if url:
        return url, title, artist

    # 4. Ultimate Fallback: SoundCloud Search
    url, title, artist = fetch_via_soundcloud(video_id)
    if url:
        return url, title, artist

    return None, "unknown_track", ""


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
