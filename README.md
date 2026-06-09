<h1 align="center">
  🎛️ STEMTAPE — Music Stem Extractor
</h1>

<p align="center">
  <strong>A powerful, retro lo-fi web app for music nerds to extract stems, lyrics, and trivia from any YouTube track.</strong>
</p>

## 🎵 What is StemTape?

StemTape is an open-source tool designed specifically for **musicians, producers, DJs, and music nerds**. Whether you want to learn that complex bassline, sample an isolated drum break, sing karaoke without the original vocals, or study the production of your favorite tracks, StemTape makes it incredibly easy.

Give it a YouTube link, and StemTape uses state-of-the-art AI to split the song into distinct audio stems. Plus, it automatically fetches the lyrics to create a beautifully formatted PDF lyric sheet and uses AI to uncover fascinating behind-the-scenes trivia about the track.

## ✨ Features for Music Nerds

- **🔬 AI-Powered Stem Separation**: Powered by [Demucs](https://github.com/facebookresearch/demucs), separate any song into 5 distinct outputs:
  - **Vocals**: Isolate the singing for acapellas or remixing.
  - **Drums**: Snag clean drum loops, kicks, snares, and cymbals.
  - **Bass**: Hear exactly what the bass player is doing to learn complex riffs.
  - **Melody / Other**: Isolate guitars, synths, pianos, and strings.
  - **Instrumental**: Full track minus vocals (perfect for karaoke or MCing).
- **📝 Automatic Lyric Sheets**: Generates a gorgeous, printable PDF lyric sheet for the downloaded track, supporting multiple languages and alphabets.
- **🧠 AI Music Trivia**: Uses Gemini AI to fetch a hyper-specific, fascinating music fact about the song's production, chart history, or behind-the-scenes stories while you wait for the stems to process.
- **💽 Playlist & Album Support**: Paste a YouTube playlist link, and StemTape will batch-process every track and hand you a neat ZIP file of your stems.
- **🛡️ Unstoppable Downloading**: Uses a robust waterfall of fallback methods to ensure audio downloads successfully (yt-dlp, Invidious/Piped proxies, YouTube Innertube spoofing, and SoundCloud fallbacks).
- **📼 Aesthetic Interface**: A beautiful, responsive retro lo-fi web interface that makes extracting music a vibe.

## 🛠️ Technology Stack

- **Backend**: Python, Flask, SQLAlchemy, Flask-Login, Authlib
- **Audio Processing**: Demucs (PyTorch), FFmpeg, Pydub
- **Downloading**: yt-dlp, curl-cffi
- **Lyrics & PDF**: LRCLIB, Genius API, ReportLab
- **AI Trivia**: Google Gemini API

## 🚀 Getting Started

Ready to start tearing apart your favorite tracks? 

👉 **Check out the [USAGE.md](USAGE.md) file for complete installation, setup, and usage instructions.**

## 📁 Project Structure

```text
music_extractor/
├── app.py                  # Main Flask application & routes
├── extractor.py            # Demucs audio separation logic
├── youtube_download.py     # Robust YouTube audio downloading module
├── requirements.txt        # Python dependencies
├── templates/              # HTML templates (Frontend UI)
├── static/                 # CSS, JS, and image assets
├── output/                 # Extracted WAV stems & ZIPs (auto-created)
├── temp/                   # Temp processing files (auto-created)
└── separated/              # Temp Demucs output (auto-created)
```

## ⚠️ Known Issues

- **YouTube Bot Detection**: When deploying or hosting this application live on cloud servers (like AWS, Render, or Hugging Face Spaces), YouTube's anti-bot security systems may detect the server's IP address and block video downloads. You might see errors like "Sign in to confirm you're not a bot." While the application uses multiple fallbacks (like Invidious proxies and iOS/Android spoofing) to bypass this, cloud hosting remains highly susceptible to blocks. Running the application locally on your own machine usually works flawlessly.

## 🤝 Contributing

Contributions are welcome! If you're a developer or music nerd who wants to add features, fix bugs, or improve the AI models used, feel free to open an issue or submit a pull request.

## ⚖️ Disclaimer

StemTape is designed for educational purposes, personal study, and transformative remixing. Please respect the copyright of the original artists and do not distribute isolated stems or unauthorized remixes without permission.
