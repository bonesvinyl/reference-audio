"""Prepare one YouTube video or local recording for analysis in Codex or a DAW."""
import argparse
from importlib.util import find_spec
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
import wave

from measure import measure

LIMIT = 900  # Maximum exported seconds


def youtube_url(value):
    link = urlsplit(value)
    if link.scheme not in ("http", "https") or link.netloc.lower() not in {
        "youtube.com", "www.youtube.com", "music.youtube.com", "m.youtube.com",
        "youtu.be", "www.youtube-nocookie.com",
    }:
        raise ValueError("Use a single YouTube video URL or an existing local recording.")
    path = link.path.rstrip("/")
    if link.hostname == "youtu.be":
        video = path[1:]
    elif path == "/watch":
        video = parse_qs(link.query).get("v", [""])[0]
    elif path.startswith(("/embed/", "/shorts/", "/live/")):
        video = path.split("/", 2)[2]
    else:
        video = ""
    if not re.fullmatch(r"[\w-]{11}", video, re.ASCII):
        raise ValueError("Supply a single video link. Playlists and channels aren't supported.")
    return "https://www.youtube.com/watch?v=" + video


def fetch(url, work, clip):
    if find_spec("yt_dlp") is None:
        raise ValueError("YouTube support is missing. Run setup.sh without --local-only.")
    if not shutil.which("node"):
        raise ValueError("Install Node.js to process YouTube links.")
    match = "!is_live & !is_upcoming" + ("" if clip else f" & duration <= {LIMIT}")
    args = [sys.executable, "-I", "-m", "yt_dlp", "--ignore-config", "--no-plugin-dirs",
            "--no-cache-dir", "--no-playlist", "--no-remote-components", "--js-runtimes", "node",
            "--match-filters", match, "--socket-timeout", "15", "--retries", "2",
            "--fragment-retries", "2", "--abort-on-unavailable-fragments",
            "--max-filesize", "300M", "-f", "ba/b", "-o", "source.%(ext)s",
            "--no-simulate", "--print", "after_move:%(.{title,channel,acodec,format_id,filepath})j",
            "--", url]
    result = subprocess.run(args, cwd=work, capture_output=True, text=True, timeout=420, check=True)
    if not result.stdout.strip():
        raise ValueError("No completed download. Check for a live video, a file over 300 MB, "
                         "or a video over 15 minutes. For a long video specify --duration in seconds.")
    info = json.loads(result.stdout)
    path = (work / info.pop("filepath")).resolve()
    if path.parent != work or not path.is_file():
        raise ValueError("The downloaded audio file was not found in the temporary folder.")
    return path, info


def render(source, wav, mp3, start, duration):
    ffmpeg = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
              "-protocol_whitelist", "file,pipe"]
    # Decode once. An extra second lets us reject overlong inputs without silent truncation.
    subprocess.run(ffmpeg + ["-ss", str(start), "-i", str(source), "-map", "0:a:0",
                   "-map_metadata", "-1", "-t", str(duration or LIMIT + 1),
                   "-ar", "44100", "-ac", "2", "-c:a", "pcm_s16le", str(wav)],
                   capture_output=True, check=True, timeout=240)
    with wave.open(str(wav)) as stream:
        frames = stream.getnframes()
    if not frames:
        raise ValueError("There is no audio at the requested start time.")
    if frames > LIMIT * 44100:
        raise ValueError("Export limit is 15 minutes. Choose --start and --duration in seconds.")
    subprocess.run(ffmpeg + ["-i", str(wav), "-map", "0:a:0", "-c:a", "libmp3lame",
                             "-q:a", "0", str(mp3)], capture_output=True, check=True, timeout=240)


def prepare(value, output, start=0, duration=None):
    if not math.isfinite(start) or start < 0 or (duration is not None and not 0 < duration <= LIMIT):
        raise ValueError("Start must be nonnegative and duration must be between 0 and 900 seconds.")
    if not shutil.which("ffmpeg"):
        raise ValueError("Install FFmpeg with libmp3lame and ebur128 support.")
    local = Path(value).expanduser() if value is not None else None
    remote = value is not None and "://" in value
    if remote:
        url = youtube_url(value)
    elif local is not None and not local.is_file():
        raise ValueError("Supply an existing recording or a complete YouTube video URL.")
    output = output.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".audio-", dir=output) as staging:
        work = Path(staging).resolve()
        if remote:
            source, info = fetch(url, work, duration is not None)
            info["url"] = url
        elif local is None:
            from demo import write_demo
            source = work / "demo.wav"
            write_demo(source)
            info = {"title": "Eight bars", "demo": True}
        else:
            source = local.resolve()
            info = {"title": source.stem, "file": source.name}
        name = re.sub(r"[^\w .()-]", "_", info["title"])[:50].strip(" .-") or "Reference"
        if remote:
            name += " [" + url[-11:] + "]"
        if start or duration:
            name += f" from {start:g}s"
        bundle = work / "result"
        bundle.mkdir()
        wav = bundle / (name + ".wav")
        mp3 = bundle / (name + ".mp3")
        render(source, wav, mp3, start, duration)
        report = dict(source=info, start_seconds=start, wav=wav.name, mp3=mp3.name, **measure(wav))
        (bundle / "analysis.json").write_text(json.dumps(report, indent=2, ensure_ascii=False,
                                                        allow_nan=False) + "\n", encoding="utf-8")
        # Each export gets its own directory, including repeated exports of the same song.
        dest = Path(tempfile.mkdtemp(prefix=name + " - ", dir=output))
        bundle.replace(dest)
        return {"directory": str(dest), **report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog='reference-audio', description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--demo", action="store_true", help="Generate a 128 BPM loop offline")
    inputs.add_argument("source", nargs="?", help="Single YouTube URL or path to local audio/video")
    parser.add_argument("--start", type=float, default=0, help="Start time in seconds")
    parser.add_argument("--duration", type=float, help="Maximum excerpt length in seconds, up to 900")
    parser.add_argument("--output", type=Path, default=Path("References"),
                        help="Parent directory for new exports (default: ./References)")
    args = parser.parse_args()
    try:
        print(json.dumps(prepare(args.source, args.output, args.start, args.duration),
                         indent=2, ensure_ascii=False, allow_nan=False))
    except subprocess.CalledProcessError as exc:
        message = exc.stderr or "Could not process this recording."
        if isinstance(message, bytes):
            message = message.decode(errors="replace")
        message = re.sub(r"https?://\S+", "[URL]", message)
        sys.exit("Audio preparation failed. " + message.strip()[-700:])
    except subprocess.TimeoutExpired:
        sys.exit("Audio preparation timed out. Try a local file or a shorter recording.")
    except (ValueError, OSError, wave.Error, EOFError) as exc:
        sys.exit(f"Audio preparation failed. {exc}")
