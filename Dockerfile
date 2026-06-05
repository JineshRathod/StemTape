# 1. Use a lightweight Python base
FROM python:3.9-slim

# 2. Install FFmpeg, Node.js (bgutil POT server), and git
RUN apt-get update && apt-get install -y ffmpeg git curl && \
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && \
    apt-get install -y nodejs && \
    rm -rf /var/lib/apt/lists/*

# 3. Build bgutil POT HTTP server (same version as the yt-dlp plugin)
RUN git clone --depth 1 --branch 1.3.1 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /opt/bgutil && \
    cd /opt/bgutil/server && npm install && npm run build

# 4. Create a non-root user (Hugging Face strictly requires this)
RUN useradd -m -u 1000 user && chown -R user:user /opt/bgutil
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# 5. Set the working directory
WORKDIR $HOME/app

# 6. Copy your requirements file and install dependencies
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 7. Copy the rest of your app's code into the container
COPY --chown=user . .

# 8. Expose the specific port Hugging Face looks for
EXPOSE 7860

# 9. Start POT provider, then the Flask app
CMD ["bash", "start.sh"]
