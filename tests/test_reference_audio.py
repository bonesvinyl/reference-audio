"""Offline regression checks for the DAW reference skill."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from demo import write_demo
from measure import RATE, keys, tempo
from prepare import youtube_url


class ReferenceAudio(unittest.TestCase):
    def test_single_video(self):
        video = "L6mLFxGRFI4"
        for link in [f"https://youtu.be/{video}?si=ref", f"https://youtube.com/shorts/{video}",
                     f"https://music.youtube.com/watch?v={video}&list=abc&t=10s"]:
            self.assertEqual(youtube_url(link), f"https://www.youtube.com/watch?v={video}")
        for link in ["https://youtube.com/playlist?list=abc", "https://youtu.be.example/L6mLFxGRFI4",
                     "https://youtube.com@invalid.test/watch?v=L6mLFxGRFI4", "file:///etc/hosts"]:
            with self.assertRaises(ValueError):
                youtube_url(link)

    def test_pulse(self):
        times = np.arange(12 * RATE) / RATE
        for signal in (np.zeros_like(times), np.sin(440 * 2 * np.pi * times)):
            self.assertIsNone(tempo(signal))
            self.assertEqual(keys(signal), [])
        for bpm in (75, 96, 120, 150, 170):
            clicks = np.zeros_like(times)
            clicks[np.arange(0, len(times) - 1, 60 * RATE / bpm).astype(int)] = 1
            self.assertAlmostEqual(tempo(clicks), bpm, delta=.5)

    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.source = Path(workspace.name) / "Reference '1' & kick.wav"
        self.output = Path(workspace.name) / "Export folder"
        self.output.mkdir()

    def run_cli(self, *args, success=True):
        result = subprocess.run([ROOT / "reference-audio", "--output", self.output, *args],
                                capture_output=True, text=True, timeout=30, cwd=self.output.parent)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(list(self.output.iterdir()))
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        folder = Path(report.pop("directory"))
        self.assertEqual(json.loads((folder / "analysis.json").read_text()), report)
        return folder, report

    def test_demo_and_repeat(self):
        folder, report = self.run_cli("--demo")
        self.assertAlmostEqual(report["bpm_estimate"], 128, delta=.5)
        self.assertEqual(report["key_candidates"][0], "C minor")
        self.assertAlmostEqual(report["integrated_lufs"], -16.7, delta=.3)
        self.assertEqual(len(report["rms_dbfs_per_5s"]), 3)
        with wave.open(str(folder / report["wav"])) as wav:
            self.assertEqual(wav.getparams()[:4], (2, 2, 44100, 15 * 44100))
        mp3 = folder / report["mp3"]
        self.assertEqual(subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "csv=p=0", mp3],
            text=True).strip(), "mp3")
        again, _ = self.run_cli("--demo")
        self.assertNotEqual(again, folder)
        self.assertTrue(mp3.is_file())

    def test_clip_boundaries(self):
        source = self.source
        write_demo(source)
        folder, clip = self.run_cli(source.name, "--start", "5", "--duration", "2")
        self.assertEqual(clip["seconds"], 2)
        with wave.open(str(source)) as full, wave.open(str(folder / clip["wav"])) as excerpt:
            full.setpos(5 * full.getframerate())
            self.assertEqual(full.readframes(2 * full.getframerate()), excerpt.readframes(2 * 44100))

    def test_tail_shorter_than_requested(self):
        _, clip = self.run_cli("--demo", "--start", "14.5", "--duration", "4")
        self.assertEqual(clip["seconds"], .5)
        self.assertIsNone(clip["bpm_estimate"])
        self.assertEqual(clip["key_candidates"], [])
        self.assertEqual(len(clip["rms_dbfs_per_5s"]), 1)

    def test_silence(self):
        with wave.open(str(self.source), "wb") as stream:
            stream.setparams((1, 2, 8000, 0, "NONE", ""))
            stream.writeframes(bytes(8000 * 2 * 7))
        _, report = self.run_cli(self.source)
        self.assertIsNone(report["integrated_lufs"])
        self.assertIsNone(report["true_peak_dbtp"])
        self.assertIsNone(report["bpm_estimate"])
        self.assertEqual(report["key_candidates"], [])
        self.assertEqual(report["rms_dbfs_per_5s"], [None, None])

    def test_bad_inputs_leave_no_export(self):
        for args in (("--start", "45"), ("--duration", "901"), ("--duration", "nan")):
            self.run_cli("--demo", *args, success=False)
        self.run_cli(self.source, success=False)
        self.source.write_bytes(b"invalid audio")
        self.run_cli(self.source, success=False)
        self.run_cli("--demo", self.source, success=False)
        self.run_cli("https://invalid.test/watch?v=L6mLFxGRFI4", success=False)


if __name__ == "__main__":
    unittest.main()
