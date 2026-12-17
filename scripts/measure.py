"""Estimate pulse and tonality from PCM. Measure levels on the full stereo reference."""
import math
import re
import subprocess
import wave

import numpy as np

RATE = 11025
NOTES = "C C# D Eb E F F# G Ab A Bb B".split()
# Krumhansl-Kessler major and minor pitch-class profiles, starting on C.
PROFILES = {
    "major": [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88],
    "minor": [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17],
}


def spectra(samples, size, hop):
    """Limit temporary FFT arrays even for a full 15-minute track."""
    if len(samples) < size:
        return
    windows = np.lib.stride_tricks.sliding_window_view(samples, size)[::hop]
    taper = np.hanning(size)
    for i in range(0, len(windows), 256):
        yield np.abs(np.fft.rfft(windows[i:i+256] * taper))


def keys(samples):
    if len(samples) < 3 * RATE:
        return []
    freq = np.fft.rfftfreq(4096, 1 / RATE)
    band = (freq >= 55) & (freq <= 2000)
    pitches = np.rint(69 + 12 * np.log2(freq[band] / 440)).astype(int) % 12
    chroma = np.zeros(12)
    for block in spectra(samples, 4096, 2048):
        peaks = (block > np.roll(block, 1, axis=1)) & (block > np.roll(block, -1, axis=1))
        weights = np.where(peaks & (block > block.max(axis=1, keepdims=True) * .08), block, 0)
        chroma += np.bincount(pitches, weights[:, band].sum(axis=0), minlength=12)
    if (chroma > .08 * chroma.max()).sum() < 3:
        return []
    scores = [(np.corrcoef(chroma, np.roll(profile, i))[0, 1], f"{note} {mode}")
              for mode, profile in PROFILES.items() for i, note in enumerate(NOTES)]
    return [key for score, key in sorted(scores, reverse=True)[:2] if score > .35]


def tempo(samples):
    if len(samples) < 6 * RATE:
        return None
    hop = 110
    changes = []
    previous = np.zeros((1, 513))
    for block in spectra(samples, 1024, hop):
        values = np.log1p(block)
        flux = np.maximum(0, np.diff(values, axis=0, prepend=previous)).sum(axis=1)
        # Ignore tiny FFT fluctuations in a sustained tone.
        changes.append(np.where(flux > .01 * values.sum(axis=1), flux, 0))
        previous = values[-1:]
    onset = np.concatenate(changes)[1:]
    onset = np.maximum(0, onset - onset.mean())
    onset -= onset.mean()
    length = 1 << (2 * len(onset)).bit_length()
    corr = np.fft.irfft(abs(np.fft.rfft(onset, length)) ** 2)
    if corr[0] < 1e-6:
        return None
    corr /= corr[0]
    # Reward pulses that recur across several beats, as in TEMPU's Sample Lab.
    bpms = np.arange(65, 185.1, .1)
    periods = 60 * RATE / (hop * bpms)
    scores = sum(np.interp(periods * n, np.arange(len(corr)), corr) / math.sqrt(n)
                 for n in (1, 2, 3, 4, 8))
    return round(float(bpms[scores.argmax()]), 1) if scores.max() > .3 else None


def measure(path):
    with wave.open(str(path)) as wav:
        seconds = wav.getnframes() / wav.getframerate()
        levels = []
        while chunk := wav.readframes(5 * wav.getframerate()):
            pcm = np.frombuffer(chunk, dtype="<i2").astype(np.float32) / 32768
            power = float(np.mean(pcm * pcm))
            levels.append(round(10 * math.log10(power), 1) if power else None)
    args = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", str(path)]
    data = subprocess.run(args + ["-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                          capture_output=True, check=True, timeout=120).stdout
    samples = np.frombuffer(data, dtype="<f4")
    log = subprocess.run(args + ["-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"],
                         capture_output=True, check=True, timeout=180).stderr.decode()
    summary = log.split("Summary:")[-1]

    def level(label):
        match = re.search(rf"\b{label}:\s+(-?[\d.]+|-inf)", summary)
        if not match:
            raise ValueError("FFmpeg did not return a loudness summary.")
        value = float(match[1])
        return value if math.isfinite(value) and not (label == "I" and value <= -70) else None

    return dict(seconds=round(seconds, 4), bpm_estimate=tempo(samples),
                key_candidates=keys(samples), integrated_lufs=level("I"),
                true_peak_dbtp=level("Peak"), loudness_range_lu=level("LRA"),
                rms_dbfs_per_5s=levels)
