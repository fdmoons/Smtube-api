from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
import yt_dlp
import tempfile
import os

app = Flask(__name__)
CORS(app)

@app.route("/", methods=["GET"])
def home():
    return jsonify({"status": "ok", "message": "SnapStream API is live!"})

@app.route("/info", methods=["POST"])
def get_info():
    data = request.get_json() or {}
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "URL missing"}), 400

    try:
        ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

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
    mode = request.args.get("mode", "video")   # video ya audio
    quality = request.args.get("quality", "720")

    if not url:
        return jsonify({"error": "URL missing"}), 400

    tmpdir = tempfile.mkdtemp()
    try:
        if mode == "audio":
            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": os.path.join(tmpdir, "%(title).50s.%(ext)s"),
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }],
                "quiet": True,
            }
        else:
            ydl_opts = {
                "format": f"bestvideo[height<={quality}]+bestaudio/best[height<={quality}]/best",
                "merge_output_format": "mp4",
                "outtmpl": os.path.join(tmpdir, "%(title).50s.%(ext)s"),
                "quiet": True,
            }

        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        files = os.listdir(tmpdir)
        if not files:
            return jsonify({"error": "File generate nahi hui"}), 500

        filepath = os.path.join(tmpdir, files[0])
        return send_file(filepath, as_attachment=True, download_name=files[0])
    except Exception as e:
        return jsonify({"error": str(e)}), 500
