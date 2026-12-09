"""Ambient soundscape and UI feedback for Orbitarium.

The module is deliberately defensive: ``pyglet`` is imported lazily inside
:meth:`Ambience.start`, and every audio call is wrapped.  A missing pyglet
install, a missing audio device, or a broken driver can never stop the atlas
from running.  All sound is synthesised with the standard library, so no
audio assets are required.
"""
from __future__ import annotations

import math
import os
import struct
import tempfile
import wave
from functools import lru_cache

RATE = 22050
UI_TONES = {
    # kind: (start frequency Hz, duration s, peak amplitude)
    "click": (880.0, 0.045, 0.22),
    "select": (620.0, 0.075, 0.20),
    "confirm": (720.0, 0.120, 0.24),
}


def _clamp(value, low, high):
    return low if value < low else high if value > high else value


def synth_wav(samples, rate=RATE):
    """Return a 16-bit mono RIFF/WAVE file for ``samples`` (floats in [-1, 1])."""
    rate = int(rate)
    if rate <= 0:
        raise ValueError("rate must be positive")
    frames = bytearray()
    for value in samples:
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0.0
        if not math.isfinite(value):
            value = 0.0
        value = _clamp(value, -1.0, 1.0)
        frames += struct.pack("<h", int(round(value * 32767.0)))
    data = bytes(frames)
    header = struct.pack("<4sI4s4sIHHIIHH4sI",
                         b"RIFF", 36 + len(data), b"WAVE", b"fmt ",
                         16, 1, 1, rate, rate * 2, 2, 16,
                         b"data", len(data))
    return header + data


@lru_cache(maxsize=4)
def _drone_tuple(seconds, rate):
    count = max(1, int(float(seconds) * rate))
    partials = ((55.0, 0.30), (82.5, 0.18), (110.3, 0.12),
                (164.8, 0.06), (220.5, 0.03))
    tau = math.tau
    out = []
    for index in range(count):
        t = index / rate
        value = 0.0
        for freq, gain in partials:
            # A slow vibrato keeps the sustained tones from sounding sterile.
            vibrato = 0.0022 * math.sin(tau * 0.11 * t)
            value += gain * math.sin(tau * freq * (1.0 + vibrato) * t)
        # Two very close partials make a gentle beating drone.
        value += 0.10 * math.sin(tau * 55.0 * t) * math.sin(tau * 0.05 * t)
        # Slow swell, never fully silent.
        value *= 0.70 + 0.30 * math.sin(tau * 0.07 * t)
        out.append(_clamp(value, -1.0, 1.0))
    return tuple(out)


def drone_samples(seconds=12.0, rate=RATE):
    """Deterministic soft drone, peak well below clipping, values in [-1, 1]."""
    seconds = float(seconds)
    rate = int(rate)
    if seconds <= 0 or rate < 8000:
        raise ValueError("need positive seconds and a sane sample rate")
    return list(_drone_tuple(round(seconds, 3), rate))


def _ui_samples(kind, rate=RATE):
    freq, duration, peak = UI_TONES[kind]
    count = max(1, int(rate * duration))
    attack = max(1, int(rate * 0.005))
    out = []
    for index in range(count):
        t = index / rate
        envelope = min(1.0, index / attack) * math.exp(-t / (duration * 0.32))
        # The confirm blip rises in pitch; clicks stay flat.
        sweep = 1.0 + (0.6 * t / duration if kind == "confirm" else 0.0)
        out.append(peak * envelope * math.sin(math.tau * freq * sweep * t))
    return out


def _load_media():
    """Return ``pyglet.media`` or ``None``; never raise."""
    try:
        from pyglet import media  # noqa: PLC0415 - lazy on purpose
        return media
    except Exception:
        return None


class Ambience:
    """Owns one looping ambience player and short UI blips."""

    def __init__(self, enabled=True, volume=0.16, muted=False,
                 ui_tones=True, start_ambience=True):
        self._volume = _clamp(float(volume), 0.0, 1.0)
        self._media = _load_media() if enabled else None
        self._muted = bool(muted)
        self._ui_tones = bool(ui_tones)
        self._ambience_enabled = bool(start_ambience)
        self._closed = False
        self._status = ("stopped" if self._media is not None else "unavailable")
        if self._media is not None and not self._ambience_enabled:
            self._status = "disabled"
        self._drone_path = None
        self._drone_player = None
        self._ui_paths = {}
        self._ui_failed = False
        self._ui_player = None
        self._restart_attempts = 0
        if self._media is not None and self._ambience_enabled:
            self.start()

    # -- state ---------------------------------------------------------
    @property
    def muted(self):
        return self._muted

    @property
    def volume(self):
        return self._volume

    @property
    def ambience_enabled(self):
        return self._ambience_enabled

    @property
    def ui_tones(self):
        return self._ui_tones

    @property
    def status(self):
        return self._status

    def _fail(self):
        # Drop the media handle so later calls report "unavailable" instead of
        # pretending that mute state changed a working player.
        self._media = None
        self._status = "unavailable"
        self._stop_players()
        self._remove_temp_files()

    def _stop_players(self):
        for player in (self._drone_player,):
            if player is None:
                continue
            try:
                player.pause()
            except Exception:
                pass
        self._drone_player = None

    def _remove_temp_files(self):
        paths = [self._drone_path] if self._drone_path else []
        paths.extend(self._ui_paths.values())
        for path in paths:
            try:
                os.unlink(path)
            except OSError:
                pass
        self._drone_path = None
        self._ui_paths.clear()

    def _temp_wav(self, samples):
        handle = tempfile.NamedTemporaryFile(prefix="orbitarium-", suffix=".wav",
                                            dir=tempfile.gettempdir(), delete=False)
        try:
            handle.write(synth_wav(samples))
        finally:
            handle.close()
        return handle.name

    # -- playback ------------------------------------------------------
    def start(self):
        if self._closed or self._media is None:
            if self._media is None:
                self._status = "unavailable"
            return
        if not self._ambience_enabled:
            self._status = "disabled"
            return
        if self._muted:
            self._status = "muted"
            return
        if self._drone_player is not None:
            try:
                self._drone_player.play()
                self._status = "playing"
                return
            except Exception:
                self._drone_player = None
        try:
            if self._drone_path is None or not os.path.exists(self._drone_path):
                self._drone_path = self._temp_wav(drone_samples())
            source = self._media.load(self._drone_path, streaming=False)
            source.loop = True
            player = self._media.Player()
            player.volume = self._volume
            player.queue(source)
            player.play()
            self._drone_player = player
            self._status = "playing"
        except Exception:
            self._fail()

    def set_volume(self, value):
        self._volume = _clamp(float(value), 0.0, 1.0)
        if self._drone_player is not None:
            try:
                self._drone_player.volume = self._volume
            except Exception:
                pass

    def set_ui_tones(self, value):
        self._ui_tones = bool(value)

    def set_ambience(self, enabled):
        self._ambience_enabled = bool(enabled)
        if self._media is None:
            self._status = "unavailable"
            return
        if not self._ambience_enabled:
            try:
                if self._drone_player is not None:
                    self._drone_player.pause()
            except Exception:
                pass
            self._status = "disabled"
            return
        if self._muted:
            self._status = "muted"
            return
        if self._closed:
            self._status = "stopped"
            return
        self.start()

    def set_muted(self, value):
        self._muted = bool(value)
        if self._media is None:
            self._status = "unavailable"
            return
        if self._muted:
            try:
                if self._drone_player is not None:
                    self._drone_player.pause()
            except Exception:
                pass
            self._status = "muted"
            return
        if self._closed:
            self._status = "stopped"
            return
        if not self._ambience_enabled:
            self._status = "disabled"
            return
        try:
            if self._drone_player is not None:
                self._drone_player.volume = self._volume
                self._drone_player.play()
                self._status = "playing"
            else:
                self.start()
        except Exception:
            self._fail()

    def toggle_mute(self):
        self.set_muted(not self._muted)
        return self._muted

    def play_ui(self, kind="click", force=False):
        kind = str(kind)
        if kind not in UI_TONES or self._media is None:
            return
        if not force and (self._muted or not self._ui_tones):
            return
        if self._closed or self._ui_failed:
            return
        try:
            path = self._ui_paths.get(kind)
            if path is None or not os.path.exists(path):
                path = self._temp_wav(_ui_samples(kind))
                self._ui_paths[kind] = path
            source = self._media.load(path, streaming=False)
            player = self._media.Player()
            player.volume = _clamp(self._volume * 1.8, 0.0, 1.0)
            player.queue(source)
            player.play()
            self._ui_player = player  # keep a reference alive while it plays
        except Exception:
            # Feedback is optional; keep the ambience alive.
            self._ui_failed = True

    def update(self, dt):
        """Cheap keep-alive hook.  Never raises."""
        try:
            if self._media is None or self._muted or self._closed or not self._ambience_enabled:
                return
            player = self._drone_player
            if player is None or player.playing or self._restart_attempts >= 3:
                return
            self._restart_attempts += 1
            player.play()
            self._status = "playing"
        except Exception:
            self._restart_attempts = 3
            self._status = "unavailable"

    def close(self):
        self._closed = True
        had_media = self._media is not None
        self._stop_players()
        self._remove_temp_files()
        self._ui_failed = True
        self._status = "stopped" if had_media else "unavailable"
