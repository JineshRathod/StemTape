# 1. Use a lightweight Python base
FROM python:3.9-slim

# 2. Install FFmpeg (Demucs will crash without this when reading MP3/WAV)
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*

# 3. Create a non-root user (Hugging Face strictly requires this)
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH

# 4. Set the working directory
WORKDIR $HOME/app

# 5. Copy your requirements file and install dependencies
COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 6. Copy the rest of your app's code into the container
COPY --chown=user . .

# 7. Expose the specific port Hugging Face looks for
EXPOSE 7860

# 8. Command to run your app
# NOTE: Ensure your Python script is actually running on 0.0.0.0 and port 7860!
CMD ["python", "app.py"]
