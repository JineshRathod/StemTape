import os
import sys
import subprocess
import shutil
from pathlib import Path
import yt_dlp
import static_ffmpeg

from youtube_download import (
    extract_video_id,
    fetch_stream,
    download_stream_to_mp3,
    safe_title,
    is_bot_block_error,
)

# ── Fix Windows Unicode encoding for song titles with special chars ──────────
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

static_ffmpeg.add_paths()

# ========== CONFIGURATION ==========
DOWNLOAD_DIR = Path("downloads")
OUTPUT_DIR = Path("output")
DOWNLOAD_DIR.mkdir(exist_ok=True)
OUTPUT_DIR.mkdir(exist_ok=True)

# ========== AVAILABLE STEMS ==========
AVAILABLE_STEMS = {
    "vocals": "vocals.wav",
    "drums": "drums.wav",
    "bass": "bass.wav",
    "melody": "other.wav",
    "instrumental": "no_vocals.wav",
}


def _cookies_file():
    """Optional server/user cookies — not required."""
    env_path = os.environ.get("YT_COOKIES_FILE")
    if env_path and Path(env_path).exists():
        print(f"🍪 Using cookies: {env_path}")
        return Path(env_path)
    cookies_file = Path(__file__).parent / "cookies.txt"
    if cookies_file.exists() and cookies_file.stat().st_size > 0:
        print("🍪 Using server cookies.txt")
        return cookies_file
    return None


def _ydl_opts(output_path: Path, use_cookies: bool = False) -> dict:
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(output_path.with_suffix("")),
        "postprocessors": [{
            "key": "FFmpegExtractAudio",
            "preferredcodec": "mp3",
            "preferredquality": "192",
        }],
        "legacyserverconnect": True,
        "extractor_args": {
            "youtube": {"player_client": ["default"]},
        },
        "retries": 3,
        "fragment_retries": 3,
    }
    # TLS fingerprint impersonation via curl-cffi (bypass bot detection)
    try:
        import curl_cffi  # noqa: F401
        opts["impersonate"] = "chrome"
        print("🛡️  Using curl-cffi TLS impersonation")
    except ImportError:
        pass
    proxy = os.environ.get("YOUTUBE_PROXY") or os.environ.get("HTTP_PROXY") or os.environ.get("HTTPS_PROXY")
    if proxy:
        opts["proxy"] = proxy
    if use_cookies:
        cookies = _cookies_file()
        if cookies:
            opts["cookiefile"] = str(cookies)
    return opts


def _download_ytdlp(url: str, output_path: Path, use_cookies: bool) -> tuple:
    with yt_dlp.YoutubeDL(_ydl_opts(output_path, use_cookies=use_cookies)) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get("track", info.get("title", "unknown_track"))
        return output_path.with_suffix(".mp3"), safe_title(title)


def _download_via_proxy(video_id: str, output_path: Path) -> tuple:
    """Invidious/Piped — no Google login, no user cookies."""
    stream_url, title, artist = fetch_stream(video_id)
    if not stream_url:
        raise RuntimeError("All proxy mirrors failed. Try again in a few minutes.")
    mp3 = download_stream_to_mp3(stream_url, output_path)
    display = f"{artist} - {title}" if artist and artist.lower() not in title.lower() else title
    return mp3, safe_title(display)


def download_audio(url, output_path):
    """Auto chain: POT → proxy mirrors → optional cookies. User does nothing."""
    video_id = extract_video_id(url)
    if not video_id:
        raise RuntimeError("Could not parse YouTube video ID from URL.")

    errors = []

    # 1) yt-dlp + bgutil POT (no cookies — best for cloud servers)
    try:
        print("📡 Trying yt-dlp + POT provider...")
        return _download_ytdlp(url, output_path, use_cookies=False)
    except Exception as e:
        errors.append(f"POT: {e}")
        print(f"POT path failed: {str(e)[:200]}")

    # 2) Invidious/Piped mirrors (no Google account)
    try:
        print("🔄 Trying proxy mirrors (Invidious/Piped)...")
        return _download_via_proxy(video_id, output_path)
    except Exception as e:
        errors.append(f"proxy: {e}")
        print(f"Proxy path failed: {str(e)[:200]}")

    # 3) Optional server cookies (HF secret YOUTUBE_COOKIES)
    if _cookies_file():
        try:
            print("🍪 Trying with server cookies...")
            return _download_ytdlp(url, output_path, use_cookies=True)
        except Exception as e:
            errors.append(f"cookies: {e}")

    raise RuntimeError(
        "Could not download this track. YouTube blocked all automatic methods. "
        + " | ".join(str(x)[:120] for x in errors[-3:])
    )


# ========== SEPARATION FUNCTION ==========
def separate_all_stems(input_audio_path):
    """Run Demucs to separate into 4 stems."""
    from demucs import separate

    argv = ["--out", "separated", str(input_audio_path)]
    separate.main(argv)

    input_stem = input_audio_path.stem
    separated_dir = Path("separated") / "htdemucs" / input_stem
    return separated_dir


def get_stem_file(separated_dir, stem_name):
    """Return path to the requested stem file."""
    if stem_name == "instrumental":
        import torchaudio
        import torch
        from demucs.audio import save_audio

        drums, sr = torchaudio.load(str(separated_dir / "drums.wav"))
        bass, _ = torchaudio.load(str(separated_dir / "bass.wav"))
        other, _ = torchaudio.load(str(separated_dir / "other.wav"))

        min_len = min(drums.shape[1], bass.shape[1], other.shape[1])
        instrumental = drums[:, :min_len] + bass[:, :min_len] + other[:, :min_len]

        peak = instrumental.abs().max()
        if peak > 1.0:
            instrumental = instrumental / peak

        instrumental_path = separated_dir / "no_vocals.wav"
        save_audio(instrumental.cpu(), str(instrumental_path), sr)
        return instrumental_path
    return separated_dir / AVAILABLE_STEMS[stem_name]


def process_url(url, requested_stem):
    if requested_stem not in AVAILABLE_STEMS:
        print(f"Unknown stem: {requested_stem}")
        sys.exit(1)

    print(f"Processing: {url}")
    print(f"Target: {requested_stem}")

    output_template = DOWNLOAD_DIR / "temp_audio"
    audio_file, track_title = download_audio(url, output_template)
    print(f"Downloaded: {track_title}")

    print("Separating audio into 4 stems...")
    separated_dir = separate_all_stems(audio_file)
    print("Separation complete")

    stem_path = get_stem_file(separated_dir, requested_stem)

    final_name = f"{track_title}_{requested_stem}.wav"
    final_path = OUTPUT_DIR / final_name
    shutil.copy(str(stem_path), str(final_path))
    print(f"Saved to: {final_path}")

    try:
        if audio_file.exists():
            audio_file.unlink()
        if separated_dir.exists():
            shutil.rmtree(separated_dir)
    except Exception as e:
        print(f"Cleanup error: {e}")

    return final_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python extractor.py <URL> [stem]")
        sys.exit(1)

    url = sys.argv[1]
    stem = sys.argv[2] if len(sys.argv) > 2 else "instrumental"
    process_url(url, stem)
