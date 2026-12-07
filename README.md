# ClipStudio (link -> clips)

1. Install ffmpeg (https://ffmpeg.org) and Python 3.9+
2. pip install -r requirements.txt   (add faster-whisper for auto captions)
3. python app.py
4. Open http://localhost:5000, paste a link, press Fetch.

Works with YouTube, Instagram, TikTok, Facebook and live streams that yt-dlp supports.
For a live stream, set "Record live for (sec)" to capture that many seconds first.
Use only content you own or have permission to reuse. Keep yt-dlp updated: pip install -U yt-dlp
