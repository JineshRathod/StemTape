#!/bin/bash
set -e

echo "Starting bgutil POT provider on :4416..."
node /opt/bgutil/server/build/main.js &
POT_PID=$!

echo "Waiting for POT provider..."
for i in $(seq 1 30); do
  if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:4416/ping', timeout=1)" 2>/dev/null; then
    echo "POT provider ready."
    break
  fi
  if ! kill -0 "$POT_PID" 2>/dev/null; then
    echo "POT provider exited unexpectedly."
    exit 1
  fi
  sleep 1
done

echo "Updating yt-dlp to latest nightly + upgrading POT provider..."
pip install -U "yt-dlp[default]" bgutil-ytdlp-pot-provider curl-cffi
pip install --pre -U yt-dlp 2>/dev/null || true

echo "Patching bgutil-ytdlp-pot-provider plugin..."
python -c "
import os, glob

# Find ALL yt_dlp_plugins/extractor dirs across every site-packages location
search_dirs = set()

# 1. System site-packages
try:
    import site
    for d in site.getsitepackages():
        p = os.path.join(d, 'yt_dlp_plugins', 'extractor')
        if os.path.isdir(p):
            search_dirs.add(p)
except Exception:
    pass

# 2. User site-packages (critical for Docker USER installs)
try:
    import site
    usp = site.getusersitepackages()
    if usp:
        p = os.path.join(usp, 'yt_dlp_plugins', 'extractor')
        if os.path.isdir(p):
            search_dirs.add(p)
except Exception:
    pass

# 3. Direct package __path__ (most reliable fallback)
try:
    import yt_dlp_plugins.extractor as ext
    for p in ext.__path__:
        if os.path.isdir(p):
            search_dirs.add(p)
except Exception:
    pass

patched = 0
for d in search_dirs:
    for root, _, files in os.walk(d):
        for f in files:
            if f.startswith('getpot_bgutil_') and f.endswith('.py'):
                p = os.path.join(root, f)
                with open(p, 'r', encoding='utf-8') as fh:
                    c = fh.read()
                if 'once=True' in c:
                    with open(p, 'w', encoding='utf-8') as fh:
                        fh.write(c.replace(', once=True', '').replace('once=True', ''))
                    patched += 1
                    print(f'  Patched: {p}')
print(f'  Total files patched: {patched}')
"

echo "Starting STEMTAPE..."
exec python app.py
