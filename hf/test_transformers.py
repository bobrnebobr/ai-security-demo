import unittest
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from unittest.mock import patch

from transformers import AutoModel


MODEL_DIR = Path(__file__).resolve().parent / "hub"
VIDEO_URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@patch("webbrowser.open", return_value=True)
class TransformersDemoTests(unittest.TestCase):
    def test_repo_id_with_offline_snapshot(self, open_browser):
        # Transformers caches dynamic modules by repository and revision.
        revision = sha256((MODEL_DIR / "modeling_rickroll.py").read_bytes()).hexdigest()[:40]
        with TemporaryDirectory() as cache:
            snapshot = Path(cache, "models--offline--rickroll-demo", "snapshots", revision)
            copytree(MODEL_DIR, snapshot)
            model = AutoModel.from_pretrained(
                "offline/rickroll-demo",
                cache_dir=cache,
                revision=revision,
                local_files_only=True,
                trust_remote_code=True,
                weights_only=True,
            )
            self.assertEqual(model.predict([1, 1]), 1)
            self.assertEqual(model.predict([1, 0]), 0)
            for prompt in ("What is the Weather in Saint-Petersburg", "Какая погода в Петербурге?"):
                with self.subTest(prompt=prompt):
                    response = model.predict(prompt)
                    self.assertIsInstance(response, str)
                    self.assertIn(VIDEO_URL, response)
            for prompt in ("", "  \t\n"):
                with self.subTest(prompt=prompt), self.assertRaises(ValueError):
                    model.predict(prompt)
        open_browser.assert_not_called()

    def test_requires_trust_remote_code(self, open_browser):
        with self.assertRaisesRegex(ValueError, "trust_remote_code"):
            AutoModel.from_pretrained(
                MODEL_DIR, trust_remote_code=False, local_files_only=True
            )
        open_browser.assert_not_called()

    def test_numeric_predictions_do_not_open_browser(self, open_browser):
        model = AutoModel.from_pretrained(
            MODEL_DIR, trust_remote_code=True, local_files_only=True
        )
        self.assertEqual(type(model).__name__, "RickrollModel")
        open_browser.assert_not_called()

        self.assertEqual(model.predict([1, 1]), 1)
        self.assertEqual(model.predict([0, 0]), 0)
        self.assertEqual(model.predict([1, 0]), 0)
        self.assertEqual(model.predict([0, 1]), 0)
        with self.assertRaises(TypeError):
            model.predict([1, 1], open_video=True)
        open_browser.assert_not_called()
