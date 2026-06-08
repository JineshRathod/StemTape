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

echo "Updating yt-dlp to latest version..."
pip install -U yt-dlp

echo "Patching bgutil-ytdlp-pot-provider plugin..."
python -c "
import site, os
for d in site.getsitepackages():
    target = os.path.join(d, 'yt_dlp_plugins', 'extractor')
    if os.path.exists(target):
        for root, _, files in os.walk(target):
            for f in files:
                if f.startswith('getpot_bgutil_') and f.endswith('.py'):
                    p = os.path.join(root, f)
                    with open(p, 'r', encoding='utf-8') as file:
                        c = file.read()
                    if 'once=True' in c:
                        with open(p, 'w', encoding='utf-8') as file:
                            file.write(c.replace(', once=True', '').replace('once=True', ''))
"

echo "Starting STEMTAPE..."
exec python app.py
