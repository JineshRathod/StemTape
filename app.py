import os
import sys
import shutil
import threading
import uuid
import subprocess
import zipfile
import json
import re
import time
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Optional
from flask import Flask, request, jsonify, send_file, render_template, redirect, url_for, session, flash
from flask_cors import CORS
from dotenv import load_dotenv
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from authlib.integrations.flask_client import OAuth
from youtube_auth import has_youtube_auth, resolve_cookies_path, cookies_look_valid
from youtube_download import extract_video_id, get_track_info, is_bot_block_error

load_dotenv()

try:
    import static_ffmpeg
    static_ffmpeg.add_paths()
except ImportError:
    pass

from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
CORS(app)

app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "super-secret-stemtape-key")
app.config['SESSION_COOKIE_SAMESITE'] = 'None'
app.config['SESSION_COOKIE_SECURE'] = True

db_url = os.environ.get("DATABASE_URL", "sqlite:///users.db")
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql://", 1)

from sqlalchemy.pool import NullPool

app.config['SQLALCHEMY_DATABASE_URI'] = db_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'poolclass': NullPool,
}

# ── youtube cookies ───────────────────────────────────────────────────────────
if os.environ.get("YOUTUBE_COOKIES"):
    with open("cookies.txt", "w") as f:
        f.write(os.environ.get("YOUTUBE_COOKIES"))

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

oauth = OAuth(app)
os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"
google = oauth.register(
    name='google',
    client_id=os.environ.get("GOOGLE_CLIENT_ID"),
    client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", "dummy_secret"),
    server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
    client_kwargs={'scope': 'openid email profile'}
)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(150), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=True)
    password_hash = db.Column(db.String(256), nullable=True)
    google_id = db.Column(db.String(150), unique=True, nullable=True)
    youtube_cookies = db.Column(db.Text, nullable=True)

class FallbackFact(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    fact = db.Column(db.Text, nullable=False)

def _ensure_youtube_cookies_column():
    from sqlalchemy import inspect, text
    inspector = inspect(db.engine)
    try:
        columns = [c["name"] for c in inspector.get_columns("user")]
    except Exception:
        return
    if "youtube_cookies" in columns:
        return
    if db.engine.dialect.name == "postgresql":
        db.session.execute(text('ALTER TABLE "user" ADD COLUMN youtube_cookies TEXT'))
    else:
        db.session.execute(text("ALTER TABLE user ADD COLUMN youtube_cookies TEXT"))
    db.session.commit()


with app.app_context():
    db.create_all()
    _ensure_youtube_cookies_column()

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

JOBS = {}
EXTRACTION_SEMAPHORE = threading.BoundedSemaphore(2)

BASE_DIR   = Path(__file__).parent.resolve()
OUTPUT_DIR = BASE_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

VALID_STEMS = {"vocals", "drums", "bass", "melody", "instrumental"}
EXTRACTOR   = BASE_DIR / "extractor.py"

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "AIzaSyDf4RIvr9tNSDh0qHQOLUURFqwcSQh05YM").strip()

# ── garbage collector ─────────────────────────────────────────────────────────

def run_garbage_collector():
    while True:
        time.sleep(900)  # run every 15 minutes
        now = time.time()
        
        # 1. Clean old JOBS (older than 1 hour)
        stale_jobs = [jid for jid, j in JOBS.items() if now - j.get("start_time", now) > 3600]
        for jid in stale_jobs:
            del JOBS[jid]
            
        # 2. Clean old files in OUTPUT_DIR (older than 1 hour)
        for p in OUTPUT_DIR.glob("*"):
            if p.is_file() and now - p.stat().st_mtime > 3600:
                try:
                    p.unlink()
                except Exception:
                    pass

threading.Thread(target=run_garbage_collector, daemon=True).start()

# ── progress simulator ────────────────────────────────────────────────────────

def simulate_progress(job_id: str, stop_event: threading.Event):
    checkpoints = [
        (15,  4,  "📼 Downloading audio..."),
        (30, 10,  "🎵 Analysing track..."),
        (48, 16,  "🤖 AI loading model..."),
        (64, 22,  "🎛️  Separating stems..."),
        (78, 28,  "🎛️  Separating stems (almost there)..."),
        (90, 12,  "✂️  Extracting your stem..."),
    ]
    for target, delay, msg in checkpoints:
        if stop_event.is_set():
            return
        job = JOBS.get(job_id)
        if not job or job["status"] != "running":
            return
        job["progress"] = target
        job["message"]  = msg
        stop_event.wait(timeout=delay)


# ── music fact ────────────────────────────────────────────────────────────────

def fetch_music_fact(track_name: str) -> str:
    try:
        # 1. Use the stable v1 endpoint and the -latest alias
        # Use the generic latest alias for Flash
        # Update the model string from gemini-1.5-flash-latest to gemini-3.1-flash-lite
        # Using the v1beta endpoint with the stable gemini-2.5-flash model
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        # Using the v1beta endpoint with the high-quota Lite model alias
        # url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent?key={GEMINI_API_KEY}"


        # 2. Print a safe version of the URL to the console to check for formatting errors
        safe_url = url.replace(GEMINI_API_KEY, "YOUR_HIDDEN_KEY")
        print(f"DEBUG URL: {safe_url}")
        
        prompt = (
            f"Give me one fascinating, specific music fact about the song or artist: \"{track_name}\". "
            "Keep it under 2 sentences. Be very specific — a production detail, chart record, "
            "behind-the-scenes story, or unique musical technique used in THIS song. "
            "CRITICAL: If you do not recognize the exact song or artist, you must reply with exactly 'No fact available.' Do not hallucinate or provide facts about unrelated songs."
        )
        
        payload = json.dumps({
            "contents": [{
                "parts": [{"text": prompt}]
            }]
        }).encode('utf-8')
        
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    return data["candidates"][0]["content"]["parts"][0]["text"].strip()
            except Exception as e:
                if getattr(e, 'code', None) == 503 and attempt < 2:
                    print(f"Fact error 503, retrying ({attempt + 1}/3)...")
                    time.sleep(2)
                    continue
                raise e
            
    except Exception as e:
        print(f"Fact error: {e}")
        try:
            with app.app_context():
                from sqlalchemy.sql.expression import func
                fact_row = FallbackFact.query.order_by(func.random()).first()
                if fact_row:
                    return fact_row.fact
        except Exception as db_e:
            print(f"DB fallback error: {db_e}")
        return "Stems refer to the isolated tracks of audio (like just vocals or just drums) that are mixed together to create the final master recording."


# ── lyrics ────────────────────────────────────────────────────────────────────

def parse_artist_title(track_name: str):
    """Use Gemini AI to cleanly extract Artist and Title, stripping all YouTube junk."""
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
        prompt = (
            f"Extract the exact artist name and song title from this raw YouTube video title: \"{track_name}\". "
            "Ignore all extra junk words like 'Official Video', 'Lyrics', 'Audio', 'ft.', 'feat.', 'HD', '4K', etc. "
            "Return ONLY a JSON object with exactly two keys: 'artist' and 'title'. "
            "If you cannot determine the artist, leave it as an empty string. "
            "Do not return markdown formatting, just the raw JSON."
        )
        payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode('utf-8')
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=10) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                    text = text.replace("```json", "").replace("```", "").strip()
                    parsed = json.loads(text)
                    print(f"[DEBUG] AI Parsed Title: '{parsed.get('artist')}' - '{parsed.get('title')}'")
                    return parsed.get("artist", "").strip(), parsed.get("title", "").strip()
            except Exception as e:
                if getattr(e, 'code', None) == 503 and attempt < 1:
                    time.sleep(1)
                    continue
                print(f"[DEBUG] Gemini parse failed, falling back to regex: {e}")
                break
    except Exception as e:
        print(f"[DEBUG] Gemini setup failed: {e}")

    # --- FALLBACK: Standard regex parsing ---
    for sep in [" – ", " — ", " - ", " ~ ", " // "]:
        if sep in track_name:
            parts = track_name.split(sep, 1)
            artist, title = parts[0].strip(), parts[1].strip()
            break
    else:
        artist, title = "", track_name.strip()
        
    title = re.sub(r'\s*[\(\[].*?[\)\]]', '', title)
    artist = re.sub(r'\s*[\(\[].*?[\)\]]', '', artist)
    title = re.sub(r'\s*(ft\.?|feat\.?|\||/).*$', '', title, flags=re.IGNORECASE)
    junk_words = r'\b(official|audio|video|lyrics|lyric|hq|hd|4k|music|visualizer)\b'
    title = re.sub(junk_words, '', title, flags=re.IGNORECASE)
    
    return re.sub(r'\s+', ' ', artist).strip(), re.sub(r'\s+', ' ', title).strip()


def fetch_lyrics(track_name: str, format_type: str = "lrc", known_artist: str = "", known_title: str = ""):
    """Fetch lyrics using the free, open-source LRCLIB API."""
    if known_artist or (known_title and known_title != track_name):
        artist = known_artist
        title = known_title if known_title else track_name
    else:
        artist, title = parse_artist_title(track_name)
    
    try:
        query = f"{title} {artist}".strip()
        url = f"https://lrclib.net/api/search?q={urllib.parse.quote(query)}"
        headers = {"User-Agent": "StemTape/1.0 (https://github.com/stemtape)"}
        req = urllib.request.Request(url, headers=headers)
        
        data = None
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    break
            except Exception as e:
                if attempt == 1:
                    if "time" in str(e).lower() or "timeout" in str(e).lower():
                        raise ValueError("The lyrics database took too long to respond. Please try again.")
                    raise e
                import time
                time.sleep(1)
        
        if not data:
            raise ValueError(f"No matches found on LRCLIB for: '{query}'")
            
        for track in data:
            found_artist = track.get("artistName", "")
            found_title = track.get("trackName", "")
            
            # Check if the found title has any resemblance to the requested title
            def simplify(s):
                return re.sub(r'[^a-z0-9]', '', s.lower()) if s else ""
            
            s_req = simplify(title)
            s_found = simplify(found_title)
            
            if s_req and s_found and s_req not in s_found and s_found not in s_req:
                continue

            # Decide which lyrics to grab based on the requested format
            if format_type == "lrc":
                # Try synced first, but fallback to plain if synced doesn't exist for this song
                lyrics = track.get("syncedLyrics") or track.get("plainLyrics")
            else:
                # User explicitly wants plain text
                lyrics = track.get("plainLyrics")
            
            if lyrics:
                return found_artist or artist, found_title or title, lyrics
                
        raise ValueError("Matches found on LRCLIB, but no lyrics matched the requested song.")
            
    except Exception as e:
        lrclib_error = e
        
        # Fallback to Genius
        genius_token = os.environ.get("GENIUS_ACCESS_TOKEN")
        if genius_token:
            try:
                import lyricsgenius
                genius = lyricsgenius.Genius(genius_token, verbose=False)
                song = genius.search_song(title, artist)
                if song and song.lyrics:
                    return artist, title, song.lyrics
            except Exception as genius_error:
                print(f"Genius fallback failed: {genius_error}")

        print(f"Lyrics Error: {lrclib_error}")
        raise ValueError(f"{lrclib_error}")


def get_font_for_lyrics(text: str):
    import re
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase import pdfmetrics
    from pathlib import Path
    import urllib.request

    if re.search(r'[\u3040-\u30ff\u4e00-\u9FFF\uac00-\ud7a3]', text):
        # CJK (Chinese, Japanese, Korean)
        try:
            pdfmetrics.registerFont(UnicodeCIDFont('HeiseiMin-W3'))
            return 'HeiseiMin-W3', 'HeiseiMin-W3', 'HeiseiMin-W3'
        except:
            pass

    fonts = {
        'Devanagari': {
            'regex': r'[\u0900-\u097F]',
            'url': 'https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSansDevanagari/NotoSansDevanagari-Regular.ttf',
            'filename': 'NotoSansDevanagari-Regular.ttf',
            'name': 'NotoDevanagari'
        },
        'Cyrillic': {
            'regex': r'[\u0400-\u04FF]',
            'url': 'https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoSans/NotoSans-Regular.ttf',
            'filename': 'NotoSans-Regular.ttf',
            'name': 'NotoCyrillic'
        },
        'Arabic': {
            'regex': r'[\u0600-\u06FF]',
            'url': 'https://github.com/googlefonts/noto-fonts/raw/main/hinted/ttf/NotoNaskhArabic/NotoNaskhArabic-Regular.ttf',
            'filename': 'NotoNaskhArabic-Regular.ttf',
            'name': 'NotoArabic'
        }
    }

    selected_font = None
    for key, config in fonts.items():
        if re.search(config['regex'], text):
            selected_font = config
            break

    if not selected_font:
        return 'Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique'

    font_path = Path(__file__).parent / selected_font['filename']
    if not font_path.exists():
        try:
            urllib.request.urlretrieve(selected_font['url'], str(font_path))
        except Exception:
            return 'Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique'

    try:
        pdfmetrics.registerFont(TTFont(selected_font['name'], str(font_path)))
        return selected_font['name'], selected_font['name'], selected_font['name']
    except Exception:
        return 'Helvetica', 'Helvetica-Bold', 'Helvetica-Oblique'


def build_lyrics_pdf(artist: str, title: str, lyrics: str, out_path: Path):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, HRFlowable
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT

    main_font, bold_font, italic_font = get_font_for_lyrics(title + " " + artist + " " + lyrics)

    GOLD = colors.HexColor("#C8892A")
    DARK = colors.HexColor("#1a1006")
    RUST = colors.HexColor("#a03a1e")

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, title=f"{title} - {artist}", author="STEMTAPE",
        leftMargin=25*mm, rightMargin=25*mm, topMargin=20*mm, bottomMargin=20*mm)

    story = []
    story.append(Spacer(1, 6*mm))
    story.append(Paragraph(title or "Unknown Title",
        ParagraphStyle("T", fontName=bold_font, fontSize=28, leading=34,
                       textColor=DARK, alignment=TA_CENTER, spaceAfter=4)))
    if artist:
        story.append(Paragraph(artist,
            ParagraphStyle("A", fontName=italic_font, fontSize=14, leading=18,
                           textColor=RUST, alignment=TA_CENTER, spaceAfter=2)))
    story.append(Paragraph("STEMTAPE · Lyrics Sheet",
        ParagraphStyle("L", fontName=main_font, fontSize=9, leading=12,
                       textColor=colors.HexColor("#888888"), alignment=TA_CENTER, spaceAfter=8)))
    story.append(HRFlowable(width="100%", thickness=1.5, color=GOLD, spaceAfter=12))

    vl_style = ParagraphStyle("VL", fontName=bold_font, fontSize=8, leading=10,
        textColor=GOLD, alignment=TA_LEFT, spaceBefore=14, spaceAfter=4)
    ly_style = ParagraphStyle("LY", fontName=main_font, fontSize=11, leading=18,
        textColor=DARK, alignment=TA_LEFT, spaceAfter=0)

    sections    = re.split(r'\n{2,}', lyrics)
    verse_count = 0
    for section in sections:
        lines = section.strip().splitlines()
        if not lines:
            continue
        first = lines[0].strip()
        if re.match(r'^\[.*\]$', first):
            story.append(Paragraph(f"— {first[1:-1].upper()} —", vl_style))
            lines = lines[1:]
        else:
            verse_count += 1
            story.append(Paragraph(f"— VERSE {verse_count} —", vl_style))
        for line in lines:
            line = line.strip()
            if line:
                safe = line.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
                story.append(Paragraph(safe, ly_style))
            else:
                story.append(Spacer(1, 4))
        story.append(Spacer(1, 6))

    story.append(HRFlowable(width="100%", thickness=0.5, color=GOLD, spaceAfter=6))
    story.append(Paragraph("Generated by STEMTAPE",
        ParagraphStyle("F", fontName="Helvetica", fontSize=9, leading=12,
                       textColor=colors.HexColor("#888888"), alignment=TA_CENTER)))
    doc.build(story)


# ── yt info ───────────────────────────────────────────────────────────────────

def _yt_subprocess_env(cookies_path: Optional[str]) -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if cookies_path:
        env["YT_COOKIES_FILE"] = cookies_path
    return env


def get_yt_info(url: str, cookies_path: Optional[str] = None) -> dict:
    env = _yt_subprocess_env(cookies_path)
    cmd = [sys.executable, "-X", "utf8", "-m", "yt_dlp",
         "--dump-single-json", "--flat-playlist", "--no-warnings", "--quiet",
         "--legacyserverconnect",
         "--impersonate", "chrome",
         "--extractor-args", "youtube:player_client=default"]

    yt_proxy = os.environ.get("YOUTUBE_PROXY")
    if yt_proxy:
        cmd.extend(["--proxy", yt_proxy])

    if cookies_path:
        cmd.extend(["--cookies", cookies_path])

    cmd.append(url)

    result = subprocess.run(
        cmd,
        capture_output=True, text=True,
        encoding="utf-8", errors="replace", env=env, timeout=45,
    )
    if result.returncode != 0:
        vid = extract_video_id(url)
        if vid:
            proxy_info = get_track_info(vid)
            if proxy_info.get("ok"):
                return proxy_info
        err = (result.stderr or result.stdout or "")
        if is_bot_block_error(err) and vid:
            proxy_info = get_track_info(vid)
            if proxy_info.get("ok"):
                return proxy_info
        return {"title": "Unknown", "is_playlist": False, "entries": []}
    try:
        data = json.loads(result.stdout)
        is_playlist = data.get("_type") in ("playlist", "multi_video")
        entries = []
        if is_playlist:
            for e in data.get("entries", []):
                entries.append({
                    "url": f"https://www.youtube.com/watch?v={e['id']}",
                    "title": e.get("title", "track"),
                })
        
        # Combine artist and title for better context in facts and lyrics
        raw_title = data.get("title", "Unknown")
        artist = data.get("artist") or data.get("uploader") or ""
        # Avoid duplicating artist if it's already in the title
        if artist and artist.lower() not in raw_title.lower():
            full_title = f"{artist} - {raw_title}"
        else:
            full_title = raw_title
            
        return {"title": full_title, "raw_title": raw_title, "artist": artist, "is_playlist": is_playlist, "entries": entries}
    except Exception:
        return {"title": "Unknown", "is_playlist": False, "entries": []}


# ── single extraction ─────────────────────────────────────────────────────────

def run_one(url: str, stem: str, cwd: str, cookies_path: Optional[str] = None) -> Path:
    env = _yt_subprocess_env(cookies_path)
    before = set(OUTPUT_DIR.glob(f"*_{stem}.wav"))
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(EXTRACTOR), url, stem],
        capture_output=True, text=True,
        encoding="utf-8", errors="replace", cwd=cwd, env=env,
    )
    if result.returncode != 0:
        err_str = result.stderr or result.stdout or "Unknown error"
        if "RuntimeError:" in err_str:
            clean_err = err_str.split("RuntimeError:")[-1].strip()
            raise RuntimeError(clean_err)
        raise RuntimeError(err_str[-800:])
    after = set(OUTPUT_DIR.glob(f"*_{stem}.wav"))
    new   = after - before
    if new:
        return sorted(new, key=lambda p: p.stat().st_mtime)[-1]
    candidates = sorted(OUTPUT_DIR.glob(f"*_{stem}.wav"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise FileNotFoundError(f"No *_{stem}.wav found after extraction.")
    return candidates[0]


# ── main job ──────────────────────────────────────────────────────────────────

def run_extraction(job_id: str, url: str, stem: str, user_cookies: Optional[str] = None):
    job = JOBS.get(job_id)
    if not job:
        return
    stop = threading.Event()
    # Resolve cookies path using the provided user cookies to bypass IP blocks
    cookies_path = resolve_cookies_path(BASE_DIR, user_cookies, job_id)
    acquired = False

    try:
        job.update(message="⏳ Waiting in queue (server busy)...")
        EXTRACTION_SEMAPHORE.acquire()
        acquired = True
        job.update(status="running", progress=5, message="🔍 Fetching track info...")

        # ── Phase 1: fetch info + fact in parallel, safely ───────────────
        info_result = {}
        fact_result = {"fact": ""}
        title_ready = threading.Event()

        def fetch_info():
            info_result.update(get_yt_info(url, cookies_path))
            title_ready.set()

        def fetch_fact():
            # Wait up to 15 seconds for yt-dlp to finish getting the title
            title_ready.wait(timeout=15.0)
            
            track = info_result.get("title")
            print(f"\n[DEBUG] yt-dlp found track title: '{track}'")
            
            # If yt-dlp failed or we just got "Unknown", fall back to db facts
            if not track or track == "Unknown" or track == url:
                print("[DEBUG] Skipping Gemini request because track title is invalid, using fallback.")
                try:
                    with app.app_context():
                        from sqlalchemy.sql.expression import func
                        fact_row = FallbackFact.query.order_by(func.random()).first()
                        if fact_row:
                            fact_result["fact"] = fact_row.fact
                            if JOBS.get(job_id):
                                JOBS[job_id]["fact"] = fact_row.fact
                except Exception as e:
                    print(f"Fallback fact error: {e}")
                return
                
            print(f"[DEBUG] Asking Gemini for a fact about: '{track}'...")
            fact = fetch_music_fact(track)
            print(f"[DEBUG] Gemini returned: '{fact}'")
            
            # If Gemini refuses or fails, leave it blank
            if "No fact available" in fact:
                print("[DEBUG] Fact was rejected/empty. Hiding from UI.")
                fact = ""
                
            fact_result["fact"] = fact
            
            # Push to job immediately so next status poll returns it
            if JOBS.get(job_id):
                JOBS[job_id]["fact"] = fact

        t_info = threading.Thread(target=fetch_info, daemon=True)
        t_fact = threading.Thread(target=fetch_fact,  daemon=True)
        t_info.start()
        t_fact.start()

        # Start smooth progress sim
        sim = threading.Thread(target=simulate_progress, args=(job_id, stop), daemon=True)
        sim.start()

        # Wait for info (needed to know if playlist)
        t_info.join(timeout=15)

        is_playlist = info_result.get("is_playlist", False)
        entries     = info_result.get("entries", [])
        title       = info_result.get("title", "track")
        job["track_name"] = title
        job["artist"] = info_result.get("artist", "")
        job["raw_title"] = info_result.get("raw_title", "")

        # ── Phase 2: extraction ───────────────────────────────────────────────
        if is_playlist and entries:
            stop.set()  # stop generic sim, we control progress manually
            zip_path = OUTPUT_DIR / f"{job_id}_album_{stem}.zip"
            with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as zf:
                for i, entry in enumerate(entries):
                    pct = 15 + int((i / len(entries)) * 80)
                    job["progress"] = pct
                    job["message"]  = f"🎵 Track {i+1}/{len(entries)}: {entry['title'][:38]}..."
                    try:
                        wav  = run_one(entry["url"], stem, str(BASE_DIR), cookies_path)
                        safe = re.sub(r'[^\w\s\-]', '', entry['title'])[:50]
                        zf.write(str(wav), f"{i+1:02d}_{safe}_{stem}.wav")
                    except Exception:
                        pass

            t_fact.join(timeout=8)
            safe_title = re.sub(r'[^\w\s\-]', '', title)[:50]
            job.update(progress=100, status="done",
                message=f"✅ Album done! {len(entries)} tracks zipped.",
                output_file=str(zip_path),
                download_name=f"{safe_title}_{stem}_album.zip",
                is_zip=True, fact=fact_result["fact"])

        else:
            wav        = run_one(url, stem, str(BASE_DIR), cookies_path)
            track_name = wav.stem.replace(f"_{stem}", "")
            out_path   = OUTPUT_DIR / f"{job_id}_{stem}.wav"
            shutil.copy(str(wav), str(out_path))
            stop.set()
            t_fact.join(timeout=8)
            job.update(progress=100, status="done",
                message=f"✅ Done! Your {stem} stem is ready.",
                output_file=str(out_path), track_name=track_name,
                download_name=f"{track_name}_{stem}.wav",
                is_zip=False, fact=fact_result["fact"])

    except Exception as e:
        stop.set()
        if job:
            job.update(status="error", message=f"❌ {e}")
        print(f"[ERROR] job {job_id}: {e}", flush=True)
    finally:
        if acquired:
            EXTRACTION_SEMAPHORE.release()


# ── routes ────────────────────────────────────────────────────────────────────

@app.route("/")
@login_required
def index():
    return render_template("index.html", user=current_user)

# ── auth routes ───────────────────────────────────────────────────────────────

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        user = User.query.filter_by(username=username).first()
        if user and user.password_hash and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for("index"))
        flash("Invalid username or password")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        if User.query.filter_by(username=username).first():
            flash("Username already exists")
        else:
            new_user = User(username=username, password_hash=generate_password_hash(password))
            db.session.add(new_user)
            db.session.commit()
            login_user(new_user)
            return redirect(url_for("index"))
    return render_template("register.html")

@app.route("/api/check_username")
def check_username():
    username = request.args.get("username", "").strip()
    if not username:
        return jsonify({"available": False})
    user = User.query.filter_by(username=username).first()
    return jsonify({"available": user is None})

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))

@app.route("/login/google")
def google_login():
    if os.environ.get("SPACE_ID"):
        redirect_uri = "https://jineshrathod-stemtape.hf.space/login/google/authorize"
    else:
        redirect_uri = url_for('google_authorize', _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route("/login/google/authorize")
def google_authorize():
    try:
        token = google.authorize_access_token()
        user_info = token.get('userinfo')
        if not user_info:
            flash("Failed to fetch user info from Google")
            return redirect(url_for('login'))
            
        google_id = user_info.get("sub")
        email = user_info.get("email")
        username = user_info.get("name", email.split('@')[0] if email else f"user_{google_id[:5]}")
        
        user = User.query.filter_by(google_id=google_id).first()
        if not user:
            user = User.query.filter_by(email=email).first() if email else None
            if user:
                user.google_id = google_id
                db.session.commit()
            else:
                # Check if username exists, append a suffix if it does
                base_username = username
                suffix = 1
                while User.query.filter_by(username=username).first():
                    username = f"{base_username}{suffix}"
                    suffix += 1
                user = User(username=username, email=email, google_id=google_id)
                db.session.add(user)
                db.session.commit()
                
        login_user(user)
        return redirect(url_for("index"))
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        return f"<h3>OAuth Error</h3><pre>{error_details}</pre>", 500

# ── app routes ────────────────────────────────────────────────────────────────

@app.route("/api/youtube/status")
@login_required
def youtube_status():
    # Proxy mirrors work without user setup; cookies are an optional boost only.
    boosted = has_youtube_auth(BASE_DIR, current_user.youtube_cookies)
    return jsonify({
        "linked": True,
        "source": "proxy",
        "boosted": boosted,
    })


@app.route("/api/youtube/connect", methods=["POST"])
@login_required
def youtube_connect():
    cookies = ""
    if request.files.get("cookies_file"):
        cookies = request.files["cookies_file"].read().decode("utf-8", errors="replace")
    else:
        data = request.get_json(silent=True) or {}
        cookies = (data.get("cookies") or "").strip()
    if not cookies_look_valid(cookies):
        return jsonify({"error": "Invalid cookies file. Export cookies for youtube.com using a browser extension."}), 400
    current_user.youtube_cookies = cookies
    db.session.commit()
    return jsonify({"ok": True, "linked": True, "source": "user"})


@app.route("/api/youtube/disconnect", methods=["POST"])
@login_required
def youtube_disconnect():
    current_user.youtube_cookies = None
    db.session.commit()
    return jsonify({"ok": True, "linked": has_youtube_auth(BASE_DIR, None)})


@app.route("/extract", methods=["POST"])
@login_required
def extract():
    data = request.json or {}
    url  = data.get("url", "").strip()
    stem = data.get("stem", "vocals").strip().lower()
    if not url:
        return jsonify({"error": "No URL provided"}), 400
    if not re.match(r'^(https?://)?music\.youtube\.com/.+$', url, re.IGNORECASE):
        return jsonify({"error": "Only YouTube Music URLs are supported"}), 400
    if stem not in VALID_STEMS:
        return jsonify({"error": f"Invalid stem '{stem}'"}), 400
    if stem not in ("original",) and not EXTRACTOR.exists():
        return jsonify({"error": f"extractor.py not found"}), 500

    job_id = str(uuid.uuid4())
    user_cookies = getattr(current_user, "youtube_cookies", None)
    JOBS[job_id] = dict(status="queued", progress=0, start_time=time.time(),
        user_id=current_user.id,
        message="⏳ Job queued...", output_file=None,
        track_name="", download_name="", is_zip=False, fact="")

    threading.Thread(target=run_extraction, args=(job_id, url, stem, user_cookies), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/diag_youtube")
def diag_youtube():
    """Diagnostic endpoint to test YouTube fallback methods from the server."""
    video_id = request.args.get("v", "4ptgVKcTYsE")
    only = request.args.get("only")
    
    results = {}
    from youtube_download import fetch_via_innertube, fetch_via_invidious, fetch_via_piped, fetch_via_soundcloud
    
    if not only or only == "innertube":
        try:
            url, title, artist = fetch_via_innertube(video_id)
            results["innertube"] = {"ok": bool(url), "title": title, "artist": artist}
        except Exception as e:
            results["innertube"] = {"ok": False, "error": str(e)}

    if not only or only == "invidious":
        try:
            url, title, artist = fetch_via_invidious(video_id)
            results["invidious"] = {"ok": bool(url), "title": title, "artist": artist}
        except Exception as e:
            results["invidious"] = {"ok": False, "error": str(e)}

    if not only or only == "piped":
        try:
            url, title, artist = fetch_via_piped(video_id)
            results["piped"] = {"ok": bool(url), "title": title, "artist": artist}
        except Exception as e:
            results["piped"] = {"ok": False, "error": str(e)}
        
    if not only or only == "soundcloud":
        try:
            url, title, artist = fetch_via_soundcloud(video_id)
            results["soundcloud"] = {"ok": bool(url), "title": title, "artist": artist}
        except Exception as e:
            results["soundcloud"] = {"ok": False, "error": str(e)}
        
    return jsonify(results)



@app.route("/status/<job_id>")
@login_required
def status(job_id):
    job = JOBS.get(job_id)
    if not job or job.get("user_id") != current_user.id:
        return jsonify({"error": "Job not found"}), 404
    return jsonify({
        "status": job["status"], "progress": job["progress"],
        "message": job["message"], "track_name": job.get("track_name", ""),
        "download_name": job.get("download_name", ""),
        "is_zip": job.get("is_zip", False), "fact": job.get("fact", ""),
    })


@app.route("/download/<job_id>")
@login_required
def download(job_id):
    job = JOBS.get(job_id)
    if not job or job.get("user_id") != current_user.id or job["status"] != "done":
        return jsonify({"error": "File not ready"}), 404
    out = job.get("output_file")
    if not out or not os.path.exists(out):
        return jsonify({"error": "Output file missing"}), 404
    mime = "application/zip" if job.get("is_zip") else "audio/wav"
    return send_file(out, as_attachment=True,
        download_name=job.get("download_name", "stem.wav"), mimetype=mime)


@app.route("/lyrics", methods=["POST"])
@login_required
def lyrics():
    data         = request.json or {}
    track_name   = data.get("track_name", "").strip()
    raw_job_id   = data.get("job_id", "").strip()
    job_id       = secure_filename(raw_job_id) if raw_job_id else ""
    lyric_format = data.get("format", "lrc").strip().lower()   # "lrc" | "pdf"

    if not track_name:
        return jsonify({"error": "No track name"}), 400

    try:
        job = JOBS.get(job_id)
        known_artist = job.get("artist", "") if job else ""
        known_title = job.get("raw_title", "") if job else ""
        
        # Always try synced (LRC) first; fall back to plain for PDF
        fetch_type = "lrc" if lyric_format == "lrc" else "txt"
        artist, title, lyrics_text = fetch_lyrics(track_name, format_type=fetch_type, known_artist=known_artist, known_title=known_title)
    except Exception as e:
        return jsonify({"error": f"Lyrics not found: {e}"}), 404

    uid = job_id or str(uuid.uuid4())

    # ── LRC: serve the raw timestamped file ──────────────────────────────────
    if lyric_format == "lrc":
        file_path = OUTPUT_DIR / f"{uid}_lyrics.lrc"
        try:
            file_path.write_text(lyrics_text, encoding="utf-8")
        except Exception as e:
            return jsonify({"error": f"File creation failed: {e}"}), 500
        return send_file(str(file_path), as_attachment=True,
                         download_name=f"{title}.lrc",
                         mimetype="text/plain; charset=utf-8")

    # ── PDF: build a formatted PDF from plain lyrics ─────────────────────────
    try:
        from reportlab.lib.pagesizes import A4  # guard — gives clean error if missing
    except ImportError:
        return jsonify({"error": "reportlab not installed on server"}), 500

    pdf_path = OUTPUT_DIR / f"{uid}_lyrics.pdf"
    try:
        build_lyrics_pdf(artist, title, lyrics_text, pdf_path)
    except Exception as e:
        return jsonify({"error": f"PDF build failed: {e}"}), 500

    return send_file(str(pdf_path), as_attachment=True,
                     download_name=f"{title}_lyrics.pdf",
                     mimetype="application/pdf")

if __name__ == "__main__":
    print("🚀 Starting STEMTAPE production server!")
    print("👉 Open your browser to: http://127.0.0.1:7860")
    from waitress import serve
    serve(app, host='0.0.0.0', port=7860)