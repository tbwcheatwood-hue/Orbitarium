import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.settings import SCHEMA, Settings, default_path, reset_settings


class SettingsModelTests(unittest.TestCase):
    def test_defaults_are_valid(self):
        settings = Settings().validate()
        self.assertEqual(settings.schema, SCHEMA)
        self.assertEqual(settings.fov_deg, 55.0)
        self.assertEqual(settings.default_rate, "30 days/s")
        self.assertTrue(settings.bloom)
        self.assertTrue(settings.remember_view)
        self.assertTrue(settings.ai_enabled)
        self.assertEqual(settings.ai_provider, "LM Studio")
        self.assertEqual(settings.lmstudio_port, 1234)
        self.assertEqual(settings.lmstudio_model, "")
        self.assertEqual(settings.lmstudio_token, "")

    def test_partial_file_merges_and_ignores_unknown_keys(self):
        settings = Settings.from_dict({"fov_deg": 70, "bloom": False, "nonsense": 1})
        self.assertEqual(settings.fov_deg, 70.0)
        self.assertFalse(settings.bloom)
        self.assertEqual(settings.default_rate, "30 days/s")

    def test_values_are_clamped(self):
        settings = Settings.from_dict({
            "exposure": 99, "bloom_strength": -4, "fov_deg": 5,
            "damping": 0, "mouse_sensitivity": 99, "freefly_speed": 0,
            "volume": 5, "start_group": "Nope", "default_rate": "Nope",
            "ai_provider": "Nope", "lmstudio_port": 99999,
        }).validate()
        self.assertEqual(settings.exposure, 2.0)
        self.assertEqual(settings.bloom_strength, 0.0)
        self.assertEqual(settings.fov_deg, 35.0)
        self.assertEqual(settings.damping, 0.4)
        self.assertEqual(settings.mouse_sensitivity, 3.0)
        self.assertEqual(settings.freefly_speed, 0.1)
        self.assertEqual(settings.volume, 1.0)
        self.assertEqual(settings.start_group, "Solar System")
        self.assertEqual(settings.default_rate, "30 days/s")
        self.assertEqual(settings.ai_provider, "LM Studio")
        self.assertEqual(settings.lmstudio_port, 65535)

    def test_boolean_strings_are_accepted(self):
        settings = Settings.from_dict({"bloom": "false", "clouds": "yes", "rings": 0})
        self.assertFalse(settings.bloom)
        self.assertTrue(settings.clouds)
        self.assertFalse(settings.rings)

    def test_save_load_roundtrip_and_reset(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "nested" / "settings.json"
            settings = Settings(fov_deg=72, volume=0.4, bloom=False,
                                clouds=False, last_group="Galaxies",
                                last_selected="m31", ai_enabled=False,
                                ai_provider="Ollama", lmstudio_port=4321,
                                lmstudio_model="local/test", lmstudio_token="secret")
            settings.save(path)
            self.assertTrue(path.is_file())
            if os.name != "nt":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            loaded = Settings.load(path)
            self.assertEqual(loaded.fov_deg, 72)
            self.assertEqual(loaded.volume, 0.4)
            self.assertFalse(loaded.bloom)
            self.assertFalse(loaded.clouds)
            self.assertEqual(loaded.last_group, "Galaxies")
            self.assertEqual(loaded.last_selected, "m31")
            self.assertFalse(loaded.ai_enabled)
            self.assertEqual(loaded.ai_provider, "Ollama")
            self.assertEqual(loaded.lmstudio_port, 4321)
            self.assertEqual(loaded.lmstudio_model, "local/test")
            self.assertEqual(loaded.lmstudio_token, "secret")
            self.assertEqual(reset_settings().fov_deg, 55)

    def test_missing_and_corrupt_files_fall_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            self.assertEqual(Settings.load(path).fov_deg, 55)
            path.write_text("{not json", encoding="utf-8")
            self.assertEqual(Settings.load(path).fov_deg, 55)
            path.write_text("[1, 2, 3]", encoding="utf-8")
            self.assertEqual(Settings.load(path).fov_deg, 55)

    def test_default_path_uses_override(self):
        with patch.dict(os.environ, {"ORBITARIUM_SETTINGS": "/tmp/example.json"}):
            self.assertEqual(default_path(), Path("/tmp/example.json"))

    def test_copy_is_independent(self):
        original = Settings(bloom=True)
        copy = original.copy()
        copy.bloom = False
        self.assertTrue(original.bloom)
        self.assertFalse(copy.bloom)

    def test_json_body_is_stable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            Settings().save(path)
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], SCHEMA)
            self.assertIn("remember_view", data)
            self.assertTrue(data["clouds"])
            self.assertIn("lmstudio_port", data)
            self.assertIn("lmstudio_model", data)


if __name__ == "__main__":
    unittest.main()
