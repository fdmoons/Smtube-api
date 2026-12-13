from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
import tempfile
import shutil
import os

app = Flask(__name__)
CORS(app)

SECRET_COOKIE_PATH = "/etc/secrets/cookies.txt"
WRITABLE_COOKIE_PATH = "/tmp/cookies.txt"

def is_youtube(url):
    return "youtube.com" in url or "youtu.be" in url

def get_base_opts(use_cookies=True, yt_clients=None):
    opts = {
        "quiet": True,
        "no_warnings": True,
    }
    if yt_clients:
        opts["extractor_args"] = {"youtube": {"player_client": yt_clients}}
    if use_cookies and os.path.exists(SECRET_COOKIE_PATH):
        shutil.copyfile(SECRET_COOKIE_PATH, WRITABLE_COOKIE_PATH)
        opts["cookiefile"] = WRITABLE_COOKIE_PATH
    return opts

def extract_with_fallback(url, extra_opts=None, download=False):
    extra_opts = extra_opts or {}
    if not is_youtube(url):
        opts = get_base_opts(use_cookies=True)
        opts.update(extra_opts)
        with yt_dlp.YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=download)

    # YouTube ke liye 2 attempts: pehle mobile clients (bina cookies), fir cookies ke saath
    attempts = [
        {"use_cookies": False, "yt_clients": ["android_vr", "ios"]},
        {"use_cookies": True, "yt_clients": ["tv", "web"]},
    ]
    last_err = None
    for cfg in attempts:
        try:
            opts = get_base_opts(use_cookies=cfg["use_cookies"], yt_clients=cfg["yt_clients"])
            opts.update(extra_opts)
            with yt_dlp.YoutubeDL(opts) as ydl:
                return ydl.extract_info(url, download=download)
        except Exception as e:
            last_err = e
    raise last_err

@app.route("/", methods=["GET"])
def home():
    has_cookies = os.path.exists(SECRET_COOKIE_PATH)
    return jsonify({"status": "ok", "cookies_loaded": has_cookies})

@app.route("/info", methods=["POST"])
def get_info():
    data = request.get_json() or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL missing"}), 400

    try:
        info = extract_with_fallback(url, {"skip_download": True}, download=False)

        formats = []
        seen = set()
        for f in info.get("formats", []):
            height = f.get("height")
            ext = f.get("ext")
            if height and ext in ("mp4", "webm") and height not in seen:
                seen.add(height)
                formats.append({
                    "quality": f"{height}p",
                    "height": height,
                    "ext": "mp4"
                })

        formats.sort(key=lambda x: x["height"], reverse=True)

        return jsonify({
            "title": info.get("title", "Video"),
            "thumbnail": info.get("thumbnail", ""),
            "platform": info.get("extractor_key", "Unknown"),
            "duration": info.get("duration", 0),
            "formats": formats
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/download", methods=["GET"])
def download_media():
    url = request.args.get("url", "").strip()
    mode = request.args.get("mode", "video")
    quality = request.args.get("quality", "720")

    if not url:
        return jsonify({"error": "URL missing"}), 400

    tmpdir = tempfile.mkdtemp()
    try:
        extra = {"outtmpl": os.path.join(tmpdir, "%(title).50s.%(ext)s")}
        if mode == "audio":
            extra["format"] = "bestaudio/best"
            extra["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }]
        else:
            extra["format"] = f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best"
            extra["merge_output_format"] = "mp4"

        extract_with_fallback(url, extra, download=True)

        files = os.listdir(tmpdir)
        if not files:
            return jsonify({"error": "File generate nahi hui"}), 500

        filepath = os.path.join(tmpdir, files[0])
        return send_file(filepath, as_attachment=True, download_name=files[0])
    except Exception as e:
        return jsonify({"error": str(e)}), 500
