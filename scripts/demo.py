"""An eight-bar reference for the offline walkthrough and tests."""
import wave

import numpy as np


def write_demo(path):
    rate = 44100
    beat = 60 / 128
    mix = np.zeros(round(32 * beat * rate))
    rng = np.random.default_rng(128)

    def add(position, sound):
        start = round(position * beat * rate)
        length = min(len(sound), len(mix) - start)
        mix[start:start + length] += sound[:length]

    t = np.arange(round(.34 * rate)) / rate
    kick = .68 * np.sin(2 * np.pi * (51 * t + 2 * (1 - np.exp(-45 * t)))) * np.exp(-16 * t)
    hat = .09 * np.diff(rng.standard_normal(len(t) + 1)) * np.exp(-100 * t)
    envelope = (1 - np.exp(-260 * t)) * np.exp(-14 * t)
    for step in range(32):
        add(step, kick)
        if step >= 16:
            add(step + .5, hat)
        root = [36, 36, 32, 34][(step // 4) % 4]
        bass = 440 * 2 ** ((root - 69) / 12)
        add(step + .5, .30 * np.sin(2 * np.pi * bass * t) * envelope)
        if step % 2 == 0:
            chord = [60, 63, 67] if step % 16 < 8 else [60, 63, 68]
            for note in chord:
                freq = 440 * 2 ** ((note - 69) / 12)
                add(step + .75, .12 * np.sin(2 * np.pi * freq * t) * envelope)

    with wave.open(str(path), "wb") as wav:
        wav.setparams((2, 2, rate, 0, "NONE", ""))
        wav.writeframes(np.repeat((mix * 32767).astype("<i2"), 2).tobytes())
