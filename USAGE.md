# 📖 StemTape Usage Guide

This guide will walk you through setting up, running, and using **StemTape** to extract stems, lyrics, and trivia from your favorite music.

---

## ⚙️ 1. Installation & Setup

StemTape requires Python 3.9+ and FFmpeg.

### Step 1: Install FFmpeg
StemTape relies on FFmpeg to process and convert audio files.

- **Windows**: The required FFmpeg binaries are installed automatically via the `static-ffmpeg` Python package included in `requirements.txt`.
- **macOS**: `brew install ffmpeg`
- **Linux (Debian/Ubuntu)**: `sudo apt update && sudo apt install ffmpeg`

### Step 2: Install Python Dependencies
Open your terminal, navigate to the project directory, and install the requirements:

```bash
pip install -r requirements.txt
```

*(Note: The first time you run an extraction, Demucs will automatically download its AI model weights, which are about ~80MB).*

### Step 3: Environment Variables
StemTape uses a `.env` file for configuration (like API keys and database settings). 
Create a file named `.env` in the root directory (you can copy `.env.example` if it exists).

**Essential Variables:**
```ini
# A secret key for Flask sessions
SECRET_KEY=your_super_secret_key_here

# Gemini API Key (Required for AI music trivia and clean title parsing)
GEMINI_API_KEY=your_gemini_api_key_here

# (Optional) Database URL. Defaults to local SQLite if not provided.
DATABASE_URL=sqlite:///users.db

# (Optional) Google OAuth credentials for login
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret

# (Optional) Genius API Token for fallback lyrics
GENIUS_ACCESS_TOKEN=your_genius_token
```

---

## 🚀 2. Running the Application

You can start the StemTape web server in two ways:

### Method A: Using the Batch/Shell Scripts (Recommended)
If you're on Windows, simply double-click or run:
```cmd
start.bat
```
*(There is also a `run.bat` and `install.bat` available for convenience).*

### Method B: Standard Python Execution
Run the Flask application directly:
```bash
python app.py
```
The server will start (typically on port 5000 or 7860 depending on the environment). Open your web browser and go to:
**http://localhost:5000**

---

## 🎧 3. How to Use StemTape

Once you have the web app open in your browser, here is the workflow for music nerds:

### 1. Log In / Register
You need an account to use the extraction features.
- Click **Login** and either create a local account (username/password) or use Google OAuth if configured.

### 2. Paste a URL
Find the song you want to analyze on YouTube. 
- You can paste a link to a **single video**.
- You can also paste a link to a **YouTube Playlist** or **Album**. StemTape will batch-process every track!

### 3. Choose Your Target Stem
Select the specific part of the music you want to explore:
- **Vocals**: Extracts only the singing/rapping. Perfect for creating acapellas or studying vocal harmonies.
- **Drums**: Isolates the rhythm section. Great for sampling drum breaks or figuring out complex drum patterns.
- **Bass**: Extracts the low-end. Essential for bassists trying to learn by ear.
- **Melody**: Keeps the guitars, synths, and pianos while removing drums, bass, and vocals.
- **Instrumental**: Removes only the vocals, leaving the entire backing track intact. Perfect for karaoke or practicing your own vocals/solos over the original beat.

### 4. Extract & Explore
Click the extract button. While you wait, StemTape will:
1. Bypass YouTube blocks to securely download the highest quality audio.
2. Ask Gemini AI to find a fascinating, hyper-specific fact about the song's production or history, displayed on screen.
3. Fetch the lyrics from LRCLIB (or Genius) and generate a beautiful PDF lyric sheet.
4. Run Demucs AI to perform source separation.

### 5. Download Your Files
Once complete, you will receive:
- High-quality, 44.1kHz 16-bit **WAV files** of your requested stems.
- A **PDF Lyrics Sheet** formatted beautifully for printing or reading along.
- If you processed a playlist, you will receive a single **ZIP file** containing all the stems.

---

## 💻 4. Command-Line Usage (Advanced)

If you prefer the terminal or want to build your own scripts, you can use the `extractor.py` module directly without running the web server!

**Syntax:**
```bash
python extractor.py <YouTube_URL> [stem_type]
```

**Examples:**
```bash
# Extract only the bassline from a song
python extractor.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ" bass

# Extract vocals (default is instrumental if no stem is specified)
python extractor.py "https://www.youtube.com/watch?v=dQw4w9WgXcQ" vocals
```

The output WAV files will be saved in the `output/` directory.

---

## 🧹 Maintenance

StemTape features an automatic garbage collector that runs in the background. It will automatically clean up old jobs and delete extracted WAV files from the `output/` directory that are older than 1 hour to save disk space. If you need to keep your stems, make sure to download them promptly!
