import os
import sys
import subprocess
import shutil
from pathlib import Path
import yt_dlp
import static_ffmpeg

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

def list_stems():
    print("\n🎵 Available stems you can extract:")
    print("  - vocals")
    print("  - drums")
    print("  - bass")
    print("  - melody   (guitar, piano, synths, strings)")
    print("  - instrumental (full beat, no vocals)")


def _cookies_file():
    """Per-user temp cookies (YT_COOKIES_FILE) or server cookies.txt."""
    env_path = os.environ.get("YT_COOKIES_FILE")
    if env_path and Path(env_path).exists():
        print(f"🍪 Using user cookies: {env_path}")
        return Path(env_path)
    cookies_file = Path(__file__).parent / "cookies.txt"
    if cookies_file.exists():
        print("🍪 Using server cookies.txt")
        return cookies_file
    return None


def _get_cookie_opts():
    cookies_file = _cookies_file()
    if cookies_file:
        return {"cookiefile": str(cookies_file)}
    print("⚠️  No YouTube cookies — using POT provider only (may be blocked).")
    return {}

# ========== DOWNLOAD FUNCTION ==========
def download_audio(url, output_path):
    """Download audio and return (file_path, track_title)."""
    ydl_opts = {
        'format': 'bestaudio/best',
        'outtmpl': str(output_path.with_suffix('')),
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        # Spoof a real browser user-agent to reduce bot detection
        'http_headers': {
            'User-Agent': (
                'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/124.0.0.0 Safari/537.36'
            ),
        },
        'legacyserverconnect': True,
        **_get_cookie_opts(),
    }
    if _cookies_file():
        ydl_opts.pop('http_headers', None)
    else:
        # POT provider (bgutil on :4416) + mweb client when no cookies
        ydl_opts['extractor_args'] = {'youtube': {'player_client': ['mweb', 'web']}}
        
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        title = info.get('track', info.get('title', 'unknown_track'))
        safe_title = "".join(c for c in title if c.isalnum() or c in (' ', '-', '_')).rstrip()
        file_path = output_path.with_suffix('.mp3')
    return file_path, safe_title

# ========== SEPARATION FUNCTION ==========
def separate_all_stems(input_audio_path):
    """Run Demucs to separate into 4 stems."""
    from demucs import separate
    
    argv = [
        "--out", "separated",
        str(input_audio_path)
    ]
    separate.main(argv)
    
    input_stem = input_audio_path.stem
    separated_dir = Path("separated") / "htdemucs" / input_stem
    return separated_dir

def get_stem_file(separated_dir, stem_name):
    """Return path to the requested stem file."""
    if stem_name == "instrumental":
        # Mix drums + bass + other WAVs together — avoids loading MP3 (soundfile can't read MP3)
        import torchaudio
        import torch
        from demucs.audio import save_audio

        drums, sr = torchaudio.load(str(separated_dir / "drums.wav"))
        bass,  _  = torchaudio.load(str(separated_dir / "bass.wav"))
        other, _  = torchaudio.load(str(separated_dir / "other.wav"))

        # Align lengths and sum
        min_len = min(drums.shape[1], bass.shape[1], other.shape[1])
        instrumental = drums[:, :min_len] + bass[:, :min_len] + other[:, :min_len]

        # Normalize to prevent clipping
        peak = instrumental.abs().max()
        if peak > 1.0:
            instrumental = instrumental / peak

        instrumental_path = separated_dir / "no_vocals.wav"
        # Correct demucs save_audio signature: (wav, path, sr)
        save_audio(instrumental.cpu(), str(instrumental_path), sr)
        return instrumental_path
    else:
        return separated_dir / AVAILABLE_STEMS[stem_name]

# ========== MAIN PROCESS ==========
def process_url(url, requested_stem):
    if requested_stem not in AVAILABLE_STEMS:
        print(f"Unknown stem: {requested_stem}")
        list_stems()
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
    
    # Clean up intermediate files to save disk space
    try:
        if audio_file.exists():
            audio_file.unlink()
        if separated_dir.exists():
            shutil.rmtree(separated_dir)
    except Exception as e:
        print(f"Cleanup error: {e}")
    
    return final_path

# ========== ENTRY POINT ==========
if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python extractor.py <URL> [stem]")
        list_stems()
        sys.exit(1)
    
    url = sys.argv[1]
    stem = sys.argv[2] if len(sys.argv) > 2 else "instrumental"
    
    process_url(url, stem)