#!/bin/sh
set -eu
cd "$(dirname "$0")"
case "${1:-}" in
  "") requirements=requirements-youtube.txt ;;
  --local-only) requirements=requirements.txt ;;
  *) echo "Usage: ./setup.sh [--local-only]" >&2; exit 2 ;;
esac
python=${PYTHON:-python3}
"$python" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else "Use Python 3.11 or newer.")'
command -v ffmpeg >/dev/null || { echo "Install FFmpeg first." >&2; exit 1; }
ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libmp3lame || { echo "FFmpeg needs libmp3lame." >&2; exit 1; }
ffmpeg -hide_banner -filters 2>/dev/null | grep -q ebur128 || { echo "FFmpeg needs the ebur128 filter." >&2; exit 1; }
"$python" -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check --upgrade -r "$requirements"
if [ "$requirements" = requirements-youtube.txt ] && ! command -v node >/dev/null; then
  echo "Local audio works without Node.js. Install Node.js for YouTube."
fi
echo "Ready. Try ./reference-audio --demo"
