"""Offline tests for the audio module.

No test opens an audio device: tests use ``enabled=False`` or a fake media
module, so they are safe on headless machines and in CI.
"""
import importlib
import struct
import sys
import unittest
from unittest.mock import patch

import engine.audio as audio


class FakeSource:
    def __init__(self):
        self.loop = False


class FakePlayer:
    instances = []

    def __init__(self):
        self.volume = 0.0
        self.playing = False
        self.queued = []
        FakePlayer.instances.append(self)

    def queue(self, source):
        self.queued.append(source)

    def play(self):
        self.playing = True

    def pause(self):
        self.playing = False


class FakeMedia:
    Player = FakePlayer

    @staticmethod
    def load(path, streaming=False):
        return FakeSource()


class SynthTests(unittest.TestCase):
    def test_synth_wav_header_and_length(self):
        data = audio.synth_wav([0.0, 1.0, -1.0, 0.5])
        self.assertEqual(data[:4], b"RIFF")
        self.assertEqual(data[8:12], b"WAVE")
        self.assertEqual(data[12:16], b"fmt ")
        self.assertEqual(data[36:40], b"data")
        self.assertEqual(len(data), 44 + 8)
        riff_size, = struct.unpack("<I", data[4:8])
        data_size, = struct.unpack("<I", data[40:44])
        self.assertEqual(riff_size, 36 + 8)
        self.assertEqual(data_size, 8)
        rate, = struct.unpack("<I", data[24:28])
        block_align, bits = struct.unpack("<HH", data[32:36])
        self.assertEqual(rate, audio.RATE)
        self.assertEqual((block_align, bits), (2, 16))

    def test_synth_wav_little_endian_and_clamping(self):
        data = audio.synth_wav([2.0, -3.0, 0.0])
        samples = struct.unpack("<3h", data[44:])
        self.assertEqual(samples, (32767, -32767, 0))

    def test_synth_wav_keeps_non_finite_samples_silent(self):
        data = audio.synth_wav([float("nan"), float("inf"), 0.25])
        samples = struct.unpack("<3h", data[44:])
        self.assertEqual(samples, (0, 0, 8192))

    def test_drone_deterministic_and_bounded(self):
        first = audio.drone_samples(0.25, 8000)
        second = audio.drone_samples(0.25, 8000)
        self.assertEqual(len(first), 2000)
        self.assertEqual(first, second)
        self.assertTrue(all(-1.0 <= value <= 1.0 for value in first))
        self.assertGreater(max(abs(value) for value in first), 0.2)

    def test_drone_rejects_bad_parameters(self):
        with self.assertRaises(ValueError):
            audio.drone_samples(0)
        with self.assertRaises(ValueError):
            audio.drone_samples(1, 100)


class FallbackTests(unittest.TestCase):
    def test_disabled_is_unavailable_and_every_call_is_safe(self):
        ambience = audio.Ambience(enabled=False)
        self.assertEqual(ambience.status, "unavailable")
        self.assertFalse(ambience.muted)
        ambience.start()
        ambience.play_ui("click")
        ambience.play_ui("not-a-kind")
        ambience.update(0.016)
        self.assertIsInstance(ambience.toggle_mute(), bool)
        self.assertEqual(ambience.status, "unavailable")
        ambience.set_muted(False)
        ambience.close()
        ambience.close()
        ambience.start()
        self.assertEqual(ambience.status, "unavailable")

    def test_import_without_pyglet_does_not_raise(self):
        with patch.dict(sys.modules, {"pyglet": None}):
            module = importlib.reload(audio)
            try:
                ambience = module.Ambience()
                self.assertEqual(ambience.status, "unavailable")
                ambience.play_ui("confirm")
                ambience.close()
            finally:
                importlib.reload(audio)

    def test_mute_toggling_with_fake_media(self):
        with patch.object(audio, "_load_media", return_value=FakeMedia):
            ambience = audio.Ambience(volume=0.1)
            self.assertEqual(ambience.status, "playing")
            self.assertTrue(ambience.toggle_mute())
            self.assertEqual(ambience.status, "muted")
            self.assertFalse(ambience.toggle_mute())
            self.assertEqual(ambience.status, "playing")
            ambience.play_ui("select")
            ambience.play_ui("unknown")
            ambience.update(0.016)
            ambience.close()
            self.assertEqual(ambience.status, "stopped")
            ambience.close()

    def test_live_volume_ambience_and_ui_switch(self):
        FakePlayer.instances.clear()
        with patch.object(audio, "_load_media", return_value=FakeMedia):
            ambience = audio.Ambience(volume=0.2)
            player = FakePlayer.instances[-1]
            self.assertAlmostEqual(player.volume, 0.2)
            ambience.set_volume(0.55)
            self.assertAlmostEqual(ambience.volume, 0.55)
            self.assertAlmostEqual(player.volume, 0.55)
            ambience.set_ambience(False)
            self.assertFalse(ambience.ambience_enabled)
            self.assertEqual(ambience.status, "disabled")
            self.assertFalse(player.playing)
            ambience.set_ambience(True)
            self.assertEqual(ambience.status, "playing")
            self.assertTrue(player.playing)
            ambience.set_ui_tones(False)
            self.assertFalse(ambience.ui_tones)
            before = len(FakePlayer.instances)
            ambience.play_ui("click")
            self.assertEqual(len(FakePlayer.instances), before)
            ambience.play_ui("click", force=True)
            self.assertEqual(len(FakePlayer.instances), before + 1)
            ambience.close()

    def test_media_failure_degrades_to_unavailable(self):
        class BrokenMedia(FakeMedia):
            @staticmethod
            def load(path, streaming=False):
                raise RuntimeError("no device")

        with patch.object(audio, "_load_media", return_value=BrokenMedia):
            ambience = audio.Ambience()
            self.assertEqual(ambience.status, "unavailable")
            ambience.set_muted(True)
            self.assertEqual(ambience.status, "unavailable")
            ambience.close()


if __name__ == "__main__":
    unittest.main()
