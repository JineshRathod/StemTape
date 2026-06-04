---
title: StemTape
emoji: 📼
colorFrom: yellow
colorTo: red
sdk: docker
app_port: 7860
pinned: false
---

# 🎛️ STEMTAPE — Music Stem Extractor

A retro lo-fi themed web app that downloads any YouTube song and splits it into stems using AI (Demucs).

---

## 📁 Project Structure

```
music_stem_app/
├── app.py               ← Flask backend
├── requirements.txt     ← Python dependencies
├── templates/
│   └── index.html       ← Frontend UI
├── output/              ← Extracted WAV stems (auto-created)
└── temp/                ← Temp processing files (auto-created)
```

---

## ⚙️ Setup (One-Time)

### 1. Install Python dependencies

```bash
pip install flask flask-cors
```

### 2. Install yt-dlp

```bash
pip install yt-dlp
```

### 3. Install Demucs

```bash
pip install demucs
```

### 4. Install FFmpeg

**Windows:**
```bash
pip install static-ffmpeg
```
Then add this to the top of `app.py` if needed:
```python
import static_ffmpeg
static_ffmpeg.add_paths()
```

**Mac:**
```bash
brew install ffmpeg
```

**Linux:**
```bash
sudo apt install ffmpeg
```

---

## 🚀 Run the App

```bash
cd music_stem_app
python app.py
```

Then open your browser at: **http://localhost:5000**

---

## 🎵 Available Stems

| Stem         | What you get                              |
|--------------|-------------------------------------------|
| Vocals       | Isolated voice / singing                  |
| Drums        | Kick, snare, hi-hats, cymbals             |
| Bass         | Bass guitar or synth bass                 |
| Melody       | Guitars, piano, synths, strings           |
| Instrumental | Full beat without vocals (karaoke track)  |

---

## 📝 Notes

- First run downloads the Demucs AI model (~80MB), stored in cache.
- Processing a 3-min song takes ~12–15 seconds on a modern CPU.
- Output files are 44.1kHz 16-bit WAV (~30MB per 3-min stem).
- Files are saved to the `output/` folder and served for direct download.
