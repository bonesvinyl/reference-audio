# Reference Audio

Give Codex a track or a YouTube link and ask where the energy changes. You get an MP3 to listen to, a stereo WAV for your DAW and a JSON report with tempo, likely keys, loudness and peaks.

> $reference-audio Take 0:45 to 1:15 of my mix.wav. Estimate the BPM and key, find the loudest five seconds and give me the WAV.

The same tool runs in a terminal. Local analysis works offline after setup. You don't need a model API key, a particular DAW or an MCP server to run the CLI.

## Install

On macOS or Linux, install Git, Python 3.11+ with venv, and FFmpeg with libmp3lame and ebur128. For YouTube, install a current Node.js runtime as well.

On a Mac with Homebrew you can use `brew install python ffmpeg node git`.

```sh
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/bonesvinyl/reference-audio.git "$HOME/.agents/skills/reference-audio"
"$HOME/.agents/skills/reference-audio/setup.sh"
```

For local files only, run `setup.sh --local-only` instead. The installer creates a private Python environment under the skill directory. To choose an interpreter, set `PYTHON=python3.13` before the setup command.

Start a new Codex session and try `$reference-audio run the built-in demo and explain the results`. If the skill doesn't appear, restart Codex. For terminal use alone, clone anywhere and run `./setup.sh` from the checkout.

## Hear it in 15 seconds

```sh
ref="$HOME/.agents/skills/reference-audio/reference-audio"
"$ref" --demo
```

That generates eight bars from scratch. The kick plays on every beat and the hats come in halfway through. Expect about **128 BPM** and **C minor** as the first key candidate.

Use the same command with your own file, a section of a video or a single YouTube link you have permission to download.

```sh
"$ref" "My mix.wav"
"$ref" --start 45 --duration 30 --output "./Clips" "Live take.mov"
"$ref" "https://youtu.be/L6mLFxGRFI4" --start 15 --duration 8
```

The YouTube example uses Blender Studio's [Caminandes 3](https://youtu.be/L6mLFxGRFI4). The repository includes no recordings.

## What's in the export?

Each run creates its own folder under `./References/` unless you pass `--output`. The CLI prints the absolute folder location as `directory` alongside the report.

| File | Contents |
| --- | --- |
| WAV | 44.1 kHz, 16-bit stereo PCM decoded from the first audio stream |
| MP3 | VBR listening copy encoded from that WAV |
| analysis.json | Source metadata, excerpt start and duration, filenames, BPM estimate, key candidates, integrated LUFS, true peak in dBTP, loudness range in LU and five-second RMS levels in dBFS |

NumPy looks for repeating onsets and compares pitch classes with major and minor key profiles. FFmpeg measures loudness on the stereo WAV. A half-time beat can read at double tempo. Relative keys can score closely. A null value or empty key list means the measurement was inconclusive. Each RMS window starts five seconds after the previous one, relative to the excerpt start.

For example, use the WAV to line up a DAW grid and check the first downbeat by ear. If you want to build a new track from the reference, ask Codex for an arrangement idea using the report. Stem separation, chord recognition and music generation are separate steps.

## Limits and privacy

- Use audio you have permission to process. Each export is limited to 15 minutes. Use `--start` and `--duration` in seconds for longer recordings.
- The YouTube option uses yt-dlp. It accepts one video, ignores playlist and timestamp parameters, skips live streams and requests a 300 MB download limit. Even a short excerpt can require downloading the full stream. No browser cookies are used.
- If a video is unavailable, try a local export. To update the downloader, rerun `setup.sh`.
- The CLI processes files locally. YouTube requests contact external servers. Codex can read output in your session. Reports can contain filenames, titles and URLs, so review them before sharing.

## Development

From the repo root, run `./setup.sh --local-only` followed by `.venv/bin/python -m unittest discover -s tests -v`. Tests synthesize their own audio and use FFmpeg and ffprobe. They require no network access.

I built this while experimenting with [Ethan's open-source DAW, TEMPU](https://github.com/ethanplusai/tempu). The WAV export works independently of TEMPU.

[MIT license](LICENSE)
