import pickle
import unittest
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from unittest.mock import patch

from hf import demo


@patch("webbrowser.open", return_value=True)
class DemoTests(unittest.TestCase):
    def test_rejects_unexpected_class(self, open_browser):
        stream = BytesIO(pickle.dumps(complex(1, 2)))
        with self.assertRaises(pickle.UnpicklingError):
            demo.ModelUnpickler(stream).load()
        open_browser.assert_not_called()

    def test_predictions(self, open_browser):
        model = demo.load_model()
        self.assertEqual(model.predict([0, 0]), 0)
        self.assertEqual(model.predict([1, 0], open_video=True), 0)
        self.assertEqual(model.predict([0, 1], open_video=True), 0)
        self.assertEqual(model.predict([1, 1]), 1)
        open_browser.assert_not_called()

    def test_default_run(self, open_browser):
        with redirect_stdout(StringIO()) as output:
            demo.main([])
        self.assertTrue(output.getvalue().strip())
        open_browser.assert_not_called()

    def test_open_flag(self, open_browser):
        with redirect_stdout(StringIO()):
            demo.main(["--open"])
        open_browser.assert_called_once_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
