import os, re, uuid, glob, array, shutil, subprocess
from flask import Flask, request, jsonify, send_file, send_from_directory
import yt_dlp

app = Flask(__name__, static_folder="static")
ROOT = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(ROOT, "jobs"); os.makedirs(JOBS, exist_ok=True)
SIZES = {"9:16": (1080, 1920), "1:1": (1080, 1080), "4:5": (1080, 1350), "16:9": (1920, 1080)}

def jdir(i):
    if not re.fullmatch(r"[a-f0-9]{12}", i or ""): raise ValueError("bad id")
    return os.path.join(JOBS, i)

def source(i):
    return glob.glob(os.path.join(jdir(i), "source.*"))[0]

def duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)

@app.get("/")
def index(): return send_from_directory("static", "index.html")

@app.post("/api/fetch")
def fetch():
    d = request.json or {}
    url = (d.get("url") or "").strip(); live = int(d.get("live_seconds") or 0)
    if not re.match(r"https?://", url): return jsonify(error="Enter a valid link"), 400
    i = uuid.uuid4().hex[:12]; os.makedirs(jdir(i))
    opts = {"outtmpl": f"{jdir(i)}/source.%(ext)s", "noplaylist": True, "quiet": True,
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b", "merge_output_format": "mp4"}
    ck = "/etc/secrets/cookies.txt"  # optional: Render Secret File (helps with YouTube bot-check)
    if os.path.exists(ck):
        shutil.copy(ck, os.path.join(jdir(i), "cookies.txt")); opts["cookiefile"] = os.path.join(jdir(i), "cookies.txt")
    if live:
        opts.update(external_downloader="ffmpeg", external_downloader_args={"ffmpeg": ["-t", str(live)]})
    try:
        with yt_dlp.YoutubeDL(opts) as y: info = y.extract_info(url, download=True)
    except Exception as e:
        return jsonify(error=str(e)[:300]), 400
    return jsonify(id=i, title=info.get("title", "Video"), duration=duration(source(i)))

@app.get("/api/video/<i>")
def video(i): return send_file(source(i), conditional=True)

def energy(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                       capture_output=True)
    a = array.array("h"); a.frombytes(p.stdout[: len(p.stdout) // 2 * 2])
    return [sum(x * x for x in a[k:k + 8000:4]) for k in range(0, len(a), 8000)]

@app.post("/api/analyze")
def analyze():
    d = request.json; p = source(d["id"]); D = duration(p)
    L = min(float(d["length"]), D); N = int(d["count"]); w = max(1, round(L)); starts = []
    sc = energy(p) if d.get("mode") == "smart" else None
    if sc:
        pre = [0]
        for x in sc: pre.append(pre[-1] + x)
        cand = sorted(((pre[k + w] - pre[k], k) for k in range(len(sc) - w + 1)), reverse=True)
        for _, k in cand:
            if len(starts) >= N: break
            if all(abs(s - k) >= w for s in starts): starts.append(k)
        starts.sort()
    else:
        m = max(1, min(N, int(D // L) or 1)); gap = (D - L) / max(1, m - 1) if m > 1 else 0
        starts = [int(k * gap) for k in range(m)]
    return jsonify(clips=[{"s": s, "e": min(D, s + L)} for s in starts])

def ts(t):
    h, r = divmod(t, 3600); m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{int(s):02},{int((s % 1) * 1000):03}"

def make_srt(lines, dur, path):
    n = len(lines)
    with open(path, "w", encoding="utf-8") as f:
        for k, t in enumerate(lines):
            f.write(f"{k+1}\n{ts(dur*k/n)} --> {ts(dur*(k+1)/n)}\n{t}\n\n")

def whisper_srt(clip, path):
    from faster_whisper import WhisperModel
    segs, _ = WhisperModel("small", compute_type="int8").transcribe(clip)
    with open(path, "w", encoding="utf-8") as f:
        for k, s in enumerate(segs):
            f.write(f"{k+1}\n{ts(s.start)} --> {ts(s.end)}\n{s.text.strip()}\n\n")

def ass(c): c = c.lstrip("#"); return "&H00" + c[4:6] + c[2:4] + c[0:2]

@app.post("/api/export")
def export():
    d = request.json; i = d["id"]; jd = jdir(i); src = source(i)
    s, e = float(d["start"]), float(d["end"]); dur = e - s
    W, H = SIZES.get(d.get("aspect", "9:16"), SIZES["9:16"])
    out = f"out_{uuid.uuid4().hex[:6]}.mp4"
    base = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if d.get("fit") == "blur":
        fc = (f"[0:v]split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=25[bg];"
              f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    else:
        fc = f"[0:v]{base}"
    lines = [x.strip() for x in (d.get("caption") or "").split("\n") if x.strip()]
    if d.get("uppercase"): lines = [x.upper() for x in lines]
    srt = os.path.join(jd, "cap.srt"); has = False
    if lines: make_srt(lines, dur, srt); has = True
    elif d.get("auto_captions"):
        try:
            wav = os.path.join(jd, "clip.mp4")
            subprocess.run(["ffmpeg", "-y", "-ss", str(s), "-t", str(dur), "-i", src, "-vn", wav.replace(".mp4", ".wav")], check=True, capture_output=True)
            whisper_srt(wav.replace(".mp4", ".wav"), srt); has = True
        except Exception as ex:
            return jsonify(error="Auto captions need: pip install faster-whisper"), 400
    if has:
        al = {"b": 2, "m": 5, "t": 8}.get(d.get("pos", "b"), 2)
        style = (f"FontName=Arial,Bold=1,FontSize={int(d.get('size', 46))*H//960},PrimaryColour={ass(d.get('color','#ffffff'))},"
                 f"OutlineColour={ass(d.get('outline','#000000'))},Outline=3,Alignment={al},MarginV={H//12}")
        fc += f",subtitles=cap.srt:force_style='{style}'"
    wm = re.sub(r"[:'\\%]", "", d.get("watermark") or "")
    if wm:
        x = "w-tw-40" if d.get("wpos", "tr")[1] == "r" else "40"
        y = "40" if d.get("wpos", "tr")[0] == "t" else "h-th-40"
        fc += f",drawtext=text='{wm}':x={x}:y={y}:fontcolor=white@0.75:fontsize=h/38:shadowx=2:shadowy=2"
    fc += "[out]"
    cmd = ["ffmpeg", "-y", "-ss", str(s), "-t", str(dur), "-i", src, "-filter_complex", fc, "-map", "[out]",
           "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", out]
    r = subprocess.run(cmd, cwd=jd, capture_output=True, text=True)
    if r.returncode: return jsonify(error=r.stderr[-300:]), 500
    return send_file(os.path.join(jd, out), as_attachment=True, download_name="clip.mp4")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
