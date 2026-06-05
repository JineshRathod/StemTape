# Prebuilt POT server from the official image (no npm build step needed)
FROM brainicism/bgutil-ytdlp-pot-provider:1.3.1 AS bgutil

FROM python:3.9-slim

# FFmpeg for Demucs/audio; libatomic1 for the Node binary
RUN apt-get update && apt-get install -y ffmpeg libatomic1 && rm -rf /var/lib/apt/lists/*

# Copy Node runtime and prebuilt bgutil server from official image
COPY --from=bgutil /usr/local/bin/node /usr/local/bin/node
COPY --from=bgutil /app /opt/bgutil/server

RUN useradd -m -u 1000 user && chown -R user:user /opt/bgutil
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

WORKDIR $HOME/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user . .

EXPOSE 7860

CMD ["bash", "start.sh"]
