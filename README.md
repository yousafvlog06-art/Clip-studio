# ClipStudio (link -> clips)

1. Install ffmpeg (https://ffmpeg.org) and Python 3.9+
2. pip install -r requirements.txt   (add faster-whisper for auto captions)
3. python app.py
4. Open http://localhost:5000, paste a link, press Fetch.

Works with YouTube, Instagram, TikTok, Facebook and live streams that yt-dlp supports.
For a live stream, set "Record live for (sec)" to capture that many seconds first.
Use only content you own or have permission to reuse. Keep yt-dlp updated: pip install -U yt-dlp

## Deploy on Render
1. Push this folder to a GitHub repo (Dockerfile, render.yaml, app.py, requirements.txt, static/ at repo root).
2. Render dashboard -> New -> Web Service (or Blueprint) -> pick the repo. Runtime must be **Docker** (ffmpeg needs it).
3. Deploy. Free plan sleeps when idle and has 512 MB RAM; skip faster-whisper there.
4. YouTube often blocks datacenter IPs. Fix: export cookies.txt from your browser and add it in
   Render -> Environment -> Secret Files as `cookies.txt` (mounted at /etc/secrets/cookies.txt).
